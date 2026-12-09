# Zeno Core — Aşama 1: Merkez Beyin ve Modül Mimarisi

**Durum:** Aşama 1 tasarımı + referans sözleşme kodu  
**Kapsam:** Merkezi sahiplik, modül kayıt sistemi, entegrasyon sözleşmesi,
güvenlik sınırları, VDS/Node topolojisi, veri sahipliği  
**Kod:** `backend/app/core/modules/`  
**Testler:** `backend/tests/test_module_registry.py`,
`backend/tests/test_concurrency.py`

Bu belge Aşama 1'in mimari temelini tanımlar. Harici araç entegrasyonları,
kalıcı modül kayıt API'si, Node Agent ve gelişmiş orkestrasyon sonraki
aşamalara bırakılmıştır.

---

## 1. Amaç

Zeno Control Center'ın merkez beyni Zeno'ya aittir. Zeno; kimlik, yetki,
onay, politika, modül kaydı, görev koordinasyonu, olay/durum ve denetim
kayıtlarının sahibidir.

Harici araçlar (Trizano, Prefect, ContextForge, CCAM, Git, Unity, Blender,
ComfyUI, MCP sunucuları vb.) Zeno'nun beyni değildir. Her biri:

- değiştirilebilir bir **entegrasyon adaptörü**,
- kendi işini yapan bir **yürütücü**,
- Zeno Core'un sahip olduğu verinin **tüketicisi**

konumundadır. Hiçbir araç Zeno Core'un yerine konumlandırılmaz.

Bu aşamanın amacı, araçlardan bağımsız bir merkez ve bu merkeze bağlanacak
modüllerin sözleşmesini tanımlamaktır.

---

## 2. Sistem topolojisi

```
                    ┌──────────────────────────────────────────────┐
                    │  VDS (Linux, Docker Compose)                 │
                    │                                              │
  Tarayıcı ────────▶│  frontend (Next.js)                          │
   (HTTPS)          │        │                                     │
                    │        ▼                                     │
                    │  Zeno Core API (FastAPI, modular monolith)   │
                    │        │                                     │
                    │        ├── users / roles / sessions / audit  │
                    │        ├── module registry & contracts       │
                    │        ├── approvals & policy (later)        │
                    │        └── task coordination (later)         │
                    │        │                                     │
                    │        ▼                                     │
                    │  PostgreSQL (Zeno Core source of truth)      │
                    └───────────────▲──────────────────────────────┘
                                    │  outbound HTTPS/WSS
                                    │  (nodes initiate; no inbound)
              ┌─────────────────────┼─────────────────────┐
              │                     │                     │
        ┌─────┴─────┐         ┌─────┴─────┐         ┌─────┴─────┐
        │ Windows   │         │ Windows   │         │ Windows   │
        │ Node 01   │         │ Node 02   │   ...   │ Node 04   │
        │ (future)  │         │ (future)  │         │ (future)  │
        └───────────┘         └───────────┘         └───────────┘
```

- Üretim merkezi VDS'de çalışır; yerel PC'ler merkez değildir.
- Windows makineler **dışarı doğru** bağlantı kurar. Ev/ofis modeminde port
  yönlendirme zorunlu değildir.
- Windows yönetim portları (RDP, WinRM, SMB vb.) internete açılmaz.
- Üretimde yalnızca 80/443 dışarı açılır; PostgreSQL ve backend iç ağda kalır.
- Geliştirme/test için aynı bileşenler yerelde Docker Compose ile çalışır.

---

## 3. Katman sınırları

| Katman | Sahip | Sorumluluk | Sınır kuralı |
| --- | --- | --- | --- |
| Frontend | Zeno | Operatör arayüzü | Yalnızca Core API kullanır |
| Core API | Zeno | Kimlik, RBAC, doğrulama, hata zarfı | İş kuralı içermez, servislere devreder |
| Core services | Zeno | İş kuralları, onay/politika, orkestrasyon kararı | Merkezi veri sahibi |
| Core contracts | Zeno | Manifest, grant, adaptör sözleşmesi | Araçtan bağımsız |
| Persistence | Zeno | PostgreSQL şeması, audit | Tek doğruluk kaynağı |
| Adapters | Zeno (ince) + modül | Dış araçla konuşan köprü | Core DB'sine erişemez |
| External tools | Üçüncü taraf | Kendi işini yürütür | Yetkiyi Zeno'dan alır |

Temel kurallar:

1. Modüller ve adaptörler **doğrudan Zeno veritabanına bağlanamaz**.
2. Modül kaynaklı her işlem Core API/servis katmanından geçer.
3. Core, modül çıktısını güvenilmeyen girdi olarak doğrular.
4. Modül devre dışı kaldığında veya bağlantısı kesildiğinde Core çalışmaya
   devam eder; yalnızca ilgili yetenekler kullanılamaz.
5. Modül, kullanıcı oturumu veya izinleri üzerinden işlem yapıyorsa merkezi
   RBAC ve onay kuralları aynen uygulanır.

---

## 4. Merkezi modül kayıt sistemi (A)

Her modül aşağıdaki kavramlarla temsil edilir:

| Alan | Zorunlu | Açıklama |
| --- | --- | --- |
| `module_id` | ✓ | Kararlı, URL-güvenli kimlik (`git-adapter`) |
| `name` | ✓ | Görünen ad |
| `version` | ✓ | Semver (`1.4.0`) |
| `core_api_version` | ✓ | Hedeflenen Zeno Core sözleşme sürümü (`1`) |
| `capabilities` | ✓ | Modülün Zeno'ya sunduğu yetenekler (`git.branch.create`) |
| `required_permissions` | ✓ | Modülün ihtiyaç duyduğu entegrasyon kapsamları |
| `connection_type` | ✓ | `rest_api`, `mcp`, `webhook`, `node_worker`, `external_service` |
| `description` | – | Kısa açıklama |
| `status` | çalışma zamanı | `enabled` / `disabled` |
| `health` | çalışma zamanı | `unknown` / `healthy` / `degraded` / `unavailable` + son kontrol zamanı |

### 4.1 İzin/grant modeli

- Modül izinleri kullanıcı RBAC izinlerinden ayrı bir **entegrasyon kapsamı**
  ad alanıdır: `namespace:action` (ör. `git:repo.read`).
- Modül yalnızca **bildirdiği** kapsamları isteyebilir; operatör kayıt
  sırasında açıkça **grant** eder.
- Kayıt kuralı: `required_permissions ⊆ granted_permissions`. Eksik grant
  kaydı reddeder; modül kendine yetki veremez.
- Grant'ler kayıt ömrü boyunca değişmez. Modülün kendi kendine grant ekleme
  yolu yoktur; değişiklik yalnızca merkezi bir yönetici işlemidir.
- Modül işlem yaparken `ensure_permission(module_id, scope)` sınırından geçer.

### 4.2 Aşama 1 uygulaması

`backend/app/core/modules/` altında:

- `contracts.py` — manifest, bağlantı türü, sağlık durumu, adaptör protokolü.
- `registry.py` — süreç-içi (in-memory) referans kayıt sistemi ve grant
  sınırlarının uygulanması.
- `tests/test_module_registry.py` — kendine yetki verme, grant eksikliği,
  sürüm uyumsuzluğu, disable izolasyonu ve sağlık durumu testleri.

Süreç-içi kayıt, sözleşme semantiğinin referans uygulamasıdır; **kalıcı
modül kaydı sonraki aşamadadır**. Kalıcı uygulama aşağıdaki Zeno sahipliğindeki
şemayı kullanmalıdır (öneri):

```
modules(id, module_id UNIQUE, name, version, core_api_version,
        connection_type, status, health, last_checked_at,
        created_at, updated_at)
module_capabilities(module_id FK, capability, UNIQUE(module_id, capability))
module_grants(module_id FK, scope, UNIQUE(module_id, scope))
module_health_events(id, module_id FK, status, message, created_at)
```

Tüm tablolar Zeno Core'a aittir; modül bunlara doğrudan yazamaz. Kayıt,
grant, enable/disable ve sağlık değişiklikleri merkezi audit log'a yazılır
(sonraki aşamada mevcut `audit_logs` altyapısına bağlanacaktır).

---

## 5. Ortak entegrasyon sözleşmesi (B)

### 5.1 Yaşam döngüsü

1. Modül bir **manifest** yayınlar.
2. Core manifest'i doğrular: kimlik, semver, `core_api_version`, yetenek ve
   kapsam biçimleri, tekrarlar.
3. Operatör kapsamları grant eder; eksik grant varsa kayıt reddedilir.
4. Modül `enabled` olarak kaydedilir; sağlık durumu `unknown` başlar.
5. Adaptör `check_health()` ile durum bildirir.
6. Modül işlemleri yalnızca grant edilmiş kapsamlarla ve merkezi RBAC/onay
   kuralları altında yürür.
7. Devre dışı bırakma/unregister modülü izole eder; Core etkilenmez.

### 5.2 Manifest örneği

```json
{
  "module_id": "git-adapter",
  "name": "Git Adapter",
  "version": "1.0.0",
  "core_api_version": "1",
  "connection_type": "rest_api",
  "capabilities": ["git.repository.read", "git.branch.create"],
  "required_permissions": ["git:repo.read"],
  "description": "Reads repositories and creates branches."
}
```

### 5.3 Adaptör protokolü

```python
class ModuleAdapter(Protocol):
    manifest: ModuleManifest

    async def check_health(self) -> ModuleHealthReport: ...
    async def close(self) -> None: ...
```

Adaptörler sonraki aşamalarda Core sürecinden ayrı çalışacak şekilde
tasarlanmıştır. Core'a yalnızca sözleşmede tanımlı işlemlerle bağlanır.

### 5.4 Bağlantı türleri

| Tür | Taşıma | Yön | Aşama 1 durumu |
| --- | --- | --- | --- |
| `rest_api` | HTTPS/JSON | Core → modül | Sözleşme tanımlı, uygulama yok |
| `mcp` | MCP (stdio/HTTP) | Core ↔ MCP sunucusu | Sözleşme tanımlı, uygulama yok |
| `webhook` | HTTPS callback | Modül → Core | Sözleşme tanımlı, uygulama yok |
| `node_worker` | WSS, node-initiated | Node → Core | Sözleşme tanımlı, uygulama yok |
| `external_service` | HTTPS | Core → servis | Sözleşme tanımlı, uygulama yok |

Ortak alanlar tüm türlerde aynıdır: manifest, grant, sağlık, hata semantiği,
audit. Taşıma detayları sonraki aşamada adaptör bazında uygulanır.

### 5.5 Sürümleme

- `core_api_version` şu an `"1"`. Uyumsuz modül kaydı reddedilir.
- Geriye uyumlu eklemeler aynı sürümde yapılabilir.
- Kırıcı değişiklikler yeni bir `core_api_version` ve paralel geçiş planı
  gerektirir.
- Modül sürümü semver'dir; Core hangi modül sürümünün kayıtlı olduğunu saklar.

### 5.6 Hata semantiği

- Zaman aşımı, yeniden deneme ve devre kesici **adaptörün** sorumluluğudur.
- Modül ulaşılamazsa Core ayakta kalır; ilgili işlemler fail-closed reddedilir.
- Sağlık `unavailable`/`degraded` olsa bile kayıt ve diğer modüller çalışır.
- Modül yanıtı doğrulanmadan Core verisine yazılmaz.
- Idempotency anahtarları ve kuyruklama sonraki aşamadır.

---

## 6. Yetki ve güvenlik sınırları (C)

| Tehdit | Kontrol |
| --- | --- |
| Modülün kendine yetki vermesi | `required ⊆ granted`; grant'ler kayıtta sabit |
| Kullanıcı izinlerini atlama | Modül işlemleri merkezi RBAC'den geçer |
| Onayı devre dışı bırakma | Onay kararı Core'a aittir; modül yalnızca talep eder |
| Merkezi veriyi ele geçirme | Modül Core DB'sine erişemez; yalnızca API sözleşmesi |
| Yetkisiz kapsam kullanımı | Her işlemde `ensure_permission` |
| Modül arızasının merkezi durdurması | Modül izole edilir; Core devam eder |
| Gizli bilgi sızıntısı | Modül kimlik bilgileri Core'da tutulur, audit'e yazılmaz |
| Kötü niyetli modül çıktısı | Sınırda şema/alan doğrulaması |

Ek kurallar:

- Devre dışı modülün tüm işlemleri reddedilir (`ModuleDisabledError`).
- Modülün yetenek listesi, sahip olduğu izin anlamına gelmez.
- Audit ve onay kayıtları yalnızca Core tarafından yazılır; modül audit
  geçmişini değiştiremez veya silemez.
- Modül başına kimlik bilgisi/agent token'ı ve mTLS sonraki aşamada
  eklenecek; bu aşamada sözleşme bunu engellemeyecek şekilde ayrılmıştır.

---

## 7. VDS ve Node mimarisi (D)

- **Merkez:** Linux VDS, Docker Compose, yalnızca 80/443 public; PostgreSQL
  ve backend iç ağda.
- **Node'lar:** Dört Windows PC, Core'a **outbound** bağlantı kurar
  (HTTPS/WSS). Modemde port yönlendirme gerekmez.
- Windows yönetim portları (RDP/WinRM/SMB) internete açılmaz; erişim
  gerekiyorsa VPN/SSH tüneli gibi ayrı ve denetimli bir yöntem kullanılır.
- Node Agent bu aşamada uygulanmaz; yalnızca bağlantı yönü ve güven sınırı
  tanımlanır.
- Aynı bileşenler geliştirme/test için yerelde (`localhost`) çalışabilir.
- Mimari, Windows geliştirici PC'sinden Linux VDS'e kod değişikliği
  gerektirmeden taşınabilir (env tabanlı URL/port yapılandırması).

---

## 8. Veri sahipliği (E)

| Veri | Tek doğruluk kaynağı | Modülün rolü |
| --- | --- | --- |
| Kullanıcılar, roller, oturumlar | Core PostgreSQL | Okuyamaz/yazamaz (yalnızca API) |
| Modül kaydı ve grant'ler | Core | Kendi kaydını değiştiremez |
| Onaylar, politikalar | Core | Talep eder, karar veremez |
| Audit ve olaylar | Core (append-only) | Yalnızca tetikler; değiştiremez |
| Görev metadata'sı | Core | Durum bildirir |
| Modülün yerel çalışma verisi | Modül | Sahibi olabilir, merkezi kaynak değildir |
| Dosya/asset çıktıları | Core kayıt + modül depolama | Core'a bildirir |

Kurallar:

- Modülün kendi veritabanı Zeno'nun merkezi verisinin yerine geçmez.
- Modül yerel veriyi cache/execution state olarak tutabilir; çelişkide Core
  kazanır.
- Modül verisi kaybolursa Core tutarlı kalmalıdır; yeniden senkronizasyon
  modül sorumluluğudur.
- Modül ile Core arasında paylaşılan kayıtlar sürümlenmiş API sözleşmesiyle
  taşınır; modüller birbirinin veritabanına doğrudan erişemez.
- İki modülün aynı kaynağa yazması gereken durumlar Core'un kilit/onay
  mekanizmasından geçer (sonraki aşama).

---

## 9. Hazır ve ücretsiz çözüm politikası

Yeni bir ihtiyaç için önce mevcut çözüm değerlendirilir. Kabul için:

- gerekli özellikler **ücretsiz** katmanda bulunmalı,
- zorunlu ücretli ekip lisansı/özelliği olmamalı,
- ücretsiz deneme "kalıcı ücretsiz" sayılmaz,
- lisans kullanım amacına uygun olmalı,
- Windows uyumluluğu doğrulanmalı,
- üç kullanıcı ve dört PC gereksinimi karşılanmalı,
- bakım/aktivite ve güvenlik durumu değerlendirilmeli,
- doğrulanmamış özellik "ücretsiz" varsayılmamalı.

Aşama 1'de hiçbir harici araç entegre edilmedi ve hiçbir lisans/özellik iddiası
doğrulanmış sayılmadı. Trizano, Prefect, ContextForge, CCAM ve benzeri ürünler
yalnızca ileride **opsiyonel adaptör/yürütücü** olarak değerlendirilebilir;
Zeno Core'un yerine geçemez.

---

## 10. Aşama sınırı ve sonraki işler

**Bu aşamada tamamlanan:**

- Zeno Core sahiplik ilkeleri ve katman sınırları.
- Modül manifest/grant/health kavramları ve kuralları.
- Referans registry + adaptör protokolü + testler.
- Bağlantı türleri sözleşmesi ve sürümleme.
- Güvenlik, VDS/Node ve veri sahipliği kararları.

**Sonraki aşamalara bırakılan:**

- Kalıcı modül kaydı (DB tablosu + migration).
- Modül kayıt/grant yönetim API'si ve audit entegrasyonu.
- Sağlık yoklama döngüsü, adaptör çalışma zamanı ve SDK.
- Node Agent ve outbound bağlantı protokolünün uygulanması.
- Onay motorunun zorunlu kılınması ve kaynak bazlı izinler.
- Trizano/Prefect/ContextForge/Unity/Blender/Git/ComfyUI entegrasyonları.
- Gelişmiş AI orchestration, dağıtık görev planlayıcı, pipeline motoru.

---

## 11. Aşama 1 kabul kriterleri eşlemesi

| Kriter | Kanıt |
| --- | --- |
| Gerçek PostgreSQL eşzamanlılık testleri lock beklemesini kanıtlıyor | `test_concurrency.py` ayrı bağlantıdan `pg_locks` + `pg_stat_activity` ile `granted=false`, `wait_event='advisory'` doğruluyor |
| Kullanıcı/rol/oturum/audit bozulmadı | 67 backend testi geçiyor |
| Core ↔ harici araç sınırları tanımlı | Bu belge, bölüm 2–8 |
| Modül kayıt + entegrasyon sözleşmeleri tanımlı | `app/core/modules/`, bölüm 4–5 |
| Merkezi veri sahipliği Zeno'da | Bölüm 8 |
| Modüller değiştirilebilir/bağımsız | Adaptör protokolü, manifest, grant izolasyonu |
| Ücretli özellik bağımlılığı yok | Bölüm 9; yeni bağımlılık eklenmedi |
| Frontend typecheck/build, Compose, health | Teslim raporunda |
| Gizli bilgi yok | Git kontrolü |
| README/dokümantasyon güncel | Bu belge + README |
