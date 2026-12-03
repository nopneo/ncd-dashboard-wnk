# NCD Dashboard — ติดตั้งและดูแลระบบ

แดชบอร์ดกลุ่มโรคไม่ติดต่อเรื้อรัง 6 กลุ่ม (HT, DM, CKD, Warfarin, COPD/หืด, CVD) + ภาพรวม · ดึงสดจาก HOSxP (อ่านอย่างเดียว) และ HDC ระดับอำเภอ
เปิดใน **LAN เท่านั้น** ก่อน · หน้าแดชบอร์ดเป็นตัวเลขรวม · รายชื่อผู้ป่วย (`/list/...`) เปิดได้เฉพาะเครื่องใน LAN ของ รพ.

## 0. ก่อนนำไปใช้ (สำคัญ — โดยเฉพาะ รพ. อื่น)
รหัสคลินิก/lab/ยา/ICD/สถานะจำหน่ายในโค้ดเป็นค่าเริ่มต้นของ รพ.วังน้ำเขียว — รหัสใน HOSxP ของแต่ละ รพ. ไม่เหมือนกัน
ถ้าไม่ตรง **ตัวเลขจะเพี้ยนโดยไม่มีข้อความเตือน**

1. รัน `python setup_check.py` บนเครื่องที่ต่อ HOSxP ได้ แล้วเปิดหน้า `/check` ของเว็บ
   - ตรวจสภาพแวดล้อม, การต่อฐาน, **บัญชีต้องเป็นอ่านอย่างเดียว**, ตารางที่ใช้ครบ, ภาษาไทยอ่านได้, visit ล่าสุด
   - Data Audit: ทุกรหัสที่แอปใช้ เทียบกับที่พบในข้อมูลจริง พร้อมชื่อตัวแปร env ที่ต้องแก้ (✘ = ไม่พบรหัสในฐาน, ⚠ = ไม่พบผู้ป่วย/ไม่ได้ตั้งค่า)
2. แก้ค่า env ที่ ✘/⚠ ให้ตรงกับ รพ. ของท่าน แล้วรีสตาร์ท
3. ทดลองเทียบตัวเลขแต่ละหน้ากับรายงานเดิมของคลินิก **1–2 สัปดาห์** (ให้พยาบาลผู้รับผิดชอบทวน) แล้วตั้ง `NCD_DATA_AUDITED=1` เพื่อซ่อนแถบเตือน
4. ซอฟต์แวร์เผยแพร่แบบ MIT **ไม่มีการรับประกัน** — ผู้ใช้รับผิดชอบการตีความตัวเลขทางคลินิก
5. แจ้งปัญหา: แนบผล `python setup_check.py` และยืนยันว่า **ไม่มีข้อมูลผู้ป่วย** ในไฟล์ที่แนบ (ใช้แบบฟอร์ม `.github/ISSUE_TEMPLATE/bug_report.yml`)

## 1. ติดตั้ง
```bash
pip install -r requirements.txt
cp .env.example .env        # แล้วกรอกค่าฐานข้อมูล (ห้ามเผยแพร่ไฟล์นี้) · บนเซิร์ฟเวอร์ chmod 600
python setup_check.py
python app.py               # http://127.0.0.1:5400/
```
production: `gunicorn -w 1 --threads 8 -t 180 -b 127.0.0.1:5400 app:app` (Linux — ฟังเฉพาะ 127.0.0.1 หลัง Apache **ห้าม `0.0.0.0`**: เครื่องใน LAN จะต่อพอร์ตตรงโดยไม่ผ่าน Apache · systemd ให้รันด้วยผู้ใช้ของแอปเอง ไม่ใช่ root) หรือ `waitress-serve --threads=4 --port=5400 app:app` (Windows)
**ต้องตั้ง `-t 180` (timeout)** — การเปิดหน้าครั้งแรกที่ยังไม่มีแคชดึง HOSxP หลายสิบ query ใช้เวลาหลายวินาทีถึงเกือบครึ่งนาที (ภาพรวมใช้นานที่สุด) ค่า timeout เริ่มต้นของ gunicorn (30 วินาที) อาจฆ่า worker แล้วหน้าไม่ขึ้น · แคชเก็บในหน่วยความจำต่อโปรเซส จึงใช้ **`-w 1` + หลาย thread** (แคชและตัวอุ่นแคชชุดเดียว) · เมื่อเริ่มระบบจะอุ่นแคชหน้าเริ่มต้น (ปีงบปัจจุบัน+ปีก่อน ทุกโรค) แล้วรีเฟรชทุก 10 นาที · แคชหมดอายุแล้วระบบส่งข้อมูลเดิมทันทีและรีเฟรชเบื้องหลัง สลับโรคจึงไม่ต้องรอ
ออกผ่าน reverse proxy แบบ sub-path ได้ — แอปอ่าน `X-Forwarded-Prefix` / `X-Forwarded-Proto` เอง (ดู `deploy_notes.md`)

**ถ้าหน้า HDC ว่าง ("ดึงข้อมูล HDC ไม่ได้" หรือไม่มีตัวเลข):** ฝั่ง HOSxP ใช้งานได้ปกติแต่ HDC ว่าง มักเป็นเรื่องของเครื่องเซิร์ฟเวอร์ ไม่ใช่โค้ด — ไล่ตามลำดับ
1. ตั้งรหัสใน `.env`: `NCD_HDC_PROVINCE` (จังหวัด 2 หลัก เช่น `51`) และ `NCD_HDC_DISTRICT` (**จังหวัด 2 หลัก + อำเภอ 2 หลัก** เช่น `5104`) แล้วรีสตาร์ท service — ไม่ต้องแก้ `hdc.py`
   (รหัสในแคชผูกกับจังหวัด/อำเภอ: เปลี่ยนรหัสหลังติดตั้งแล้วระบบไม่นำข้อมูลของที่เดิมมาแสดง และดึงใหม่เอง)
2. รัน **ด้วยผู้ใช้เดียวกับที่รัน service** (ไม่ใช่ root) ที่โฟลเดอร์แอป: `python setup_check.py --no-audit` → หัวข้อ "3. HDC" บอกชัดว่าติดที่ไหน
   - ✘ "เขียนโฟลเดอร์แคชไม่ได้" → ผู้ใช้ของ service เขียน `data/` ไม่ได้ (เช่น clone ด้วย root) แก้ด้วย `chown -R <ผู้ใช้ service> data` (แคชอยู่ที่ `data/hdc_cache.json`)
   - ✘ "ต่อ HDC ไม่ได้" → เซิร์ฟเวอร์ออกอินเทอร์เน็ตไป `opendata.moph.go.th` พอร์ต 443 ไม่ได้ (ไฟร์วอลล์/DNS/ต้องผ่าน proxy) — ทดสอบด้วย `curl -sI https://opendata.moph.go.th/` จากเครื่องนั้น ·
     ถ้าต้องผ่าน proxy ให้ใส่ใน unit ของ systemd: `Environment=HTTPS_PROXY=http://<proxy>:<พอร์ต>` แล้ว `systemctl daemon-reload && systemctl restart <service>` (การตั้ง proxy ใน shell ของคุณไม่มีผลกับ service)
   - ✘ "ไม่พบแถวของอำเภอ …" → รหัสอำเภอไม่ตรง บรรทัดนั้นแสดงรหัสที่พบในจังหวัดไว้ให้เลือก
   - ⚠ HTTP 429/404 → HDC จำกัดความถี่คำขอชั่วคราว รอสักครู่แล้วรันใหม่ (ระบบดึงจริงเบื้องหลังลองซ้ำเอง)
3. หน้า `/check` หัวข้อ HDC แสดงสาเหตุที่ดึงล่าสุดล้มเหลว (รวมสาเหตุเดียวกันหลายตาราง) และใน journal มีบรรทัด `ncd.hdc ... ดึงไม่สำเร็จ — <ชนิด>: <ข้อความ>` (`journalctl -u <service> | grep ncd.hdc`)
4. ดึงครั้งแรกใช้เวลาหลายนาที (HDC ถูกเรียกทีละตาราง เว้นช่วง และถอยรอเมื่อโดนจำกัดความถี่) — หลังรีสตาร์ทให้รอจนบรรทัด `HDC sync ปี … {'ok': …}` ขึ้นใน journal ก่อนเปิดหน้า HDC

**บัญชีฐานข้อมูล:** สร้างบัญชี MariaDB อ่านอย่างเดียว (`GRANT SELECT ON hos.* TO ...`) เฉพาะแอปนี้ แอปตั้ง session เป็น READ ONLY ให้อีกชั้นหนึ่ง แต่ `setup_check.py` จะแจ้ง ✘ ถ้าบัญชีมีสิทธิ์เขียน

### 1.1 ทางเข้าภายใน รพ. (โดเมนย่อยที่ชี้ IP ภายใน — ทางเดียวที่เปิดรายชื่อผู้ป่วยได้เมื่อมี Cloudflare)

ทางสาธารณะ (เช่น `https://<โดเมน รพ.>/ncd/` ผ่าน Cloudflare) ให้คนนอกเห็นเฉพาะตัวเลขรวม · หน้ารายชื่อและ `/check` ตอบ 403 เสมอ เพราะแอปต้องการให้ **ทุก** IP ในคำขอเป็น IP ภายใน และคำขอผ่าน Cloudflare มี IP สาธารณะของผู้ใช้ติดมาด้วย (แม้มาจากใน รพ.) · ทางเข้าภายในเป็นโดเมนย่อยอีกชื่อที่ DNS ชี้ไป **IP ภายใน** ของเครื่องแอป
เบราว์เซอร์ในโรงพยาบาลจึงต่อตรงถึงเครื่องแอป ไม่ผ่าน Cloudflare/อินเทอร์เน็ต — Apache ส่ง IP จริงของเครื่องเจ้าหน้าที่ (`192.168.x.x`) ต่อให้แอป
แอปนับเป็นเครื่องใน รพ. เอง (ลิงก์ “ดูรายชื่อ” และหน้า `/check` เปิดได้) และจากอินเทอร์เน็ตเปิดไม่ได้เพราะ IP ภายในใช้จากข้างนอกไม่ได้ — ใช้จากนอก รพ. ให้ต่อ VPN ของ รพ. (ห้ามเพิ่ม IP บ้าน)

**ตัวอย่าง รพ.วังน้ำเขียว:** `https://lan.wnkhos.go.th/ncd/` (DNS → `192.168.11.40`) · หน้าแรก `https://lan.wnkhos.go.th/` มีลิงก์ระบบภายในทุกตัว

1. **DNS:** เพิ่ม A record เช่น `lan` → IP ภายในของเครื่องแอป · ใน Cloudflare ต้องเป็น **DNS only (เมฆสีเทา)** — เปิด proxy (เมฆสีส้ม) แล้วใช้ไม่ได้
   (resolver/เราเตอร์บางรุ่นมี DNS rebinding protection ที่ไม่ตอบ IP ภายใน — ทดสอบจากเครื่องใน รพ. ทั้ง DNS ของ ISP และ 8.8.8.8)
2. **ใบรับรอง:** Let's Encrypt แบบ HTTP-01 ออกให้ไม่ได้ (ข้างนอกเข้าถึง IP ภายในไม่ได้) — ใช้ DNS-01 ผ่าน Cloudflare (ฟรี ต่ออายุอัตโนมัติ):
   ```bash
   dnf install certbot python3-certbot-dns-cloudflare        # หรือ apt install python3-certbot-dns-cloudflare
   # /root/.secrets/cloudflare.ini (chmod 600): dns_cloudflare_api_token = <token สิทธิ์ Zone:DNS:Edit เฉพาะโดเมนนี้>
   certbot certonly --dns-cloudflare --dns-cloudflare-credentials /root/.secrets/cloudflare.ini -d lan.<โดเมน รพ.>
   ```
3. **Apache:** vhost แยก (เช่น `/etc/httpd/conf.d/zz-lan-443.conf`) จำกัดให้เฉพาะ IP ภายใน แล้วส่งต่อแบบเดียวกับทางสาธารณะ
   (ใช้ vhost เดียวรวมทุกแอปภายในได้ — เพิ่ม `ProxyPass` ของแต่ละแอปต่อกัน):
   ```apache
   <VirtualHost *:443>
       ServerName lan.<โดเมน รพ.>
       SSLEngine on
       SSLCertificateFile    /etc/letsencrypt/live/lan.<โดเมน รพ.>/fullchain.pem
       SSLCertificateKeyFile /etc/letsencrypt/live/lan.<โดเมน รพ.>/privkey.pem
       <Location />
           Require ip 192.168.0.0/16 10.0.0.0/8 172.16.0.0/12 127.0.0.1
       </Location>
       ProxyPreserveHost On
       RequestHeader set X-Forwarded-Proto "https"
       ProxyPass        /ncd/ http://127.0.0.1:5400/
       ProxyPassReverse /ncd/ http://127.0.0.1:5400/
       <Location /ncd/>
           RequestHeader set X-Forwarded-Prefix "/ncd"
       </Location>
       RedirectMatch ^/ncd$ /ncd/
   </VirtualHost>
   ```
   `httpd -t` ผ่านแล้วค่อย `systemctl reload httpd`
4. **`.env`:** ไม่ต้องตั้งอะไรเพิ่ม — แอปตัดสินจาก IP ภายในของเครื่องเอง (ไม่มีตัวแปร LAN ให้ใส่ IP บ้าน)
5. **ทดสอบ:** จากเครื่องใน รพ. เปิด `https://lan.<โดเมน รพ.>/ncd/ht` แล้วต้องเห็นลิงก์ดูรายชื่อ และเปิดรายชื่อได้ · จากมือถือที่ใช้เน็ตมือถือ (ปิด Wi-Fi/VPN) ต้องเปิดไม่ได้

## 2. หน้าและแหล่งข้อมูล
| หน้า | ทะเบียน/นิยามผู้ป่วย | ตัวชี้วัดหลัก |
|---|---|---|
| ภาพรวม | สรุป 6 โรค + ผู้ป่วยไม่ซ้ำข้ามโรค | การ์ดต่อโรค, ตารางตัวชี้วัดหลัก, แนวโน้ม 3 ปีงบ |
| HT | `clinicmember` รหัส 002 | ความดันล่าสุดรายคน <140/90, ควบคุมไม่ได้ติดต่อกัน, ความดันวิกฤต, ขาดนัด |
| DM | `clinicmember` รหัส 001 | HbA1c ล่าสุดรายคน (<7, 7–7.9, ≥8), ภาวะแทรกซ้อนประจำปี, statin |
| CKD | **ไม่มีทะเบียนใน HOSxP** → จาก eGFR ต่ำต่อเนื่อง ≥90 วัน หรือรหัส N18 | ระยะ G3a–G5, eGFR ลดเร็ว, Admit |
| Warfarin | **ไม่มีทะเบียน** → จากการจ่ายยา warfarin | INR ในเกณฑ์, TTR (Rosendaal), INR >4.5 |
| COPD/หืด | `clinicmember` รหัส 024 / 023 | ผู้ป่วยไม่ซ้ำ, สมรรถภาพปอด, ยาพ่นควบคุม, ช่องว่างทะเบียน |
| CVD | **ไม่มีทะเบียน** → จากรหัสโรค stroke (I60–I64) / AMI (I21–I22) | รายใหม่, การป้องกันการเป็นซ้ำ, อยู่ในทะเบียน HT/DM หรือไม่ |

- ตัวชี้วัด "ควบคุมได้" นับ **รายคนจากค่าล่าสุดของช่วง** ตัวหาร = ผู้ป่วยในทะเบียนที่ยังติดตาม (คนที่ไม่มีค่านับในตัวหาร) และแสดงร้อยละที่ได้รับการตรวจคู่กัน
- ตัวชี้วัดที่ไม่มีแหล่งข้อมูลจะแสดง "ไม่มีข้อมูล" (เช่น ตรวจตา/เท้าของ DM, ส่งปรึกษา CKD, Identification Error ของ Warfarin) — ไม่ใช้ตัวเลขสมมติ
- เหตุการณ์ (เลือดออก, น้ำตาลต่ำ, AKI, ล้างไต) **นับจากรหัสโรค ICD-10** ไม่ใช่การบันทึกเหตุการณ์โดยตรง
- ปุ่ม **HDC (ทั้งอำเภอ)** แสดงข้อมูลระดับอำเภอ นิยามต่างจาก HOSxP (ทะเบียนผู้ป่วยในเขต) อย่านำสองฝั่งมาหักล้างกันตรง ๆ · ความหมายคอลัมน์ HDC ดู `docs/hdc_columns.md` · ไม่แสดงอัตราควบคุมน้ำตาลจาก HDC
- ปีงบประมาณเริ่ม 1 ต.ค. — ปีงบใหม่ช่วงแรกข้อมูลยังน้อย เลือกปีงบก่อนหน้าได้ที่ตัวกรอง

## 3. ตัวแปรสภาพแวดล้อม (`.env`)
**ฐานข้อมูลและแอป**
| ตัวแปร | ค่าเริ่มต้น | หมายเหตุ |
|---|---|---|
| `NCD_DB_MODE` | `direct` | `direct` \| `ssh` \| `keyring` (keyring = เครื่อง dev ที่ใช้ Windows Credential Manager) |
| `NCD_DB_HOST` / `NCD_DB_PORT` / `NCD_DB_NAME` | `127.0.0.1` / `3306` / `hos` | |
| `NCD_DB_USER` / `NCD_DB_PASS` | (ว่าง) | บัญชีอ่านอย่างเดียว |
| `NCD_SSH_HOST` | (ว่าง) | โหมด ssh |
| `NCD_DB_TIMEOUT` | `60` | วินาทีต่อ query |
| `NCD_HOST` / `NCD_PORT` | `127.0.0.1` / `5400` | ตอนรัน `python app.py` |
| `NCD_CACHE_TTL` | `900` | วินาที อายุแคช "สด" ของหน้า (เลยแล้วยังแสดงของเดิมแล้วรีเฟรชเบื้องหลัง) |
| `NCD_STALE_MAX` | `21600` | วินาที เก่าเกินนี้ไม่แสดงของเดิม ต้องสร้างใหม่ก่อนตอบ |
| `NCD_WARM` / `NCD_WARM_INTERVAL` | `1` / `600` | อุ่นแคชหน้าเริ่มต้นตอนเริ่มระบบและรีเฟรชทุกกี่วินาที (`NCD_WARM=0` ปิด) |
| `NCD_HOSPITAL_NAME` | โรงพยาบาลวังน้ำเขียว | แสดงที่ sidebar และท้ายหน้า |
| `NCD_DATA_AUDITED` | (ว่าง) | `1` = ซ่อนแถบเตือน "ยังไม่ได้ตรวจ" |
| `NCD_PUBLIC_MIN_CELL` | `5` | คนนอก รพ. เห็นจำนวนเสียชีวิต (CKD/CVD จาก HOSxP) 1–4 เป็น “<5” · `0` = ปิด |
| `NCD_ALLOWED_HOSTS` | (ว่าง) | ชื่อโดเมนที่เปิดหน้ารายชื่อ/`/check` ได้ เช่น `lan.wnkhos.go.th` (กัน DNS rebinding) · ว่าง = ไม่ตรวจ |
| `NCD_TRUSTED_PROXIES` | `127.0.0.1,::1` | reverse proxy ที่เชื่อ `X-Forwarded-Prefix`/`-Proto` ได้ |
| `NCD_HDC_DISTRICT` / `NCD_HDC_PROVINCE` | `3025` / `30` | รหัสอำเภอ/จังหวัดสำหรับ HDC |
| `NCD_HDC_TTL_HOURS` / `NCD_HDC_CACHE` | `24` / `data/hdc_cache.json` | HDC ดึงเข้าแคชวันละครั้งแบบเบื้องหลัง (หน้าเว็บอ่านแคชเท่านั้น) · ดึงไม่ได้/ปีงบนั้นยังไม่มีข้อมูล → ใช้ข้อมูลล่าสุดที่เคยดึงไว้ / ไฟล์แคช |

**รหัสของ รพ. (ตรวจที่ `/check`)** — ค่าเริ่มต้นในวงเล็บ
`NCD_CLINIC_HT` (002) · `NCD_CLINIC_DM` (001) · `NCD_CLINIC_COPD` (024) · `NCD_CLINIC_ASTHMA` (023) ·
`NCD_LAB_HBA1C` (271) · `NCD_LAB_INR` (2020) · `NCD_LAB_EGFR` (2135) · `NCD_LAB_LDL` (270,1956) · `NCD_LAB_UACR` (318) · `NCD_LAB_HB` (37) · `NCD_LAB_HCT` (38) ·
`NCD_DRUG_WARFARIN` · `NCD_DRUG_STATIN` · `NCD_DRUG_ANTIPLATELET` · `NCD_DRUG_ACEI_ARB` · `NCD_DRUG_INHALER_CONTROLLER` · `NCD_PROC_SPIROMETRY` (รหัส icode คั่นด้วยจุลภาค) ·
`NCD_ICD_STROKE` · `NCD_ICD_AMI` · `NCD_ICD_COPD` · `NCD_ICD_ASTHMA` · `NCD_ICD_CKD` · `NCD_ICD_DIALYSIS` · `NCD_ICD_HYPOGLYCEMIA` · `NCD_ICD_AKI` · `NCD_ICD_BLEEDING`
(prefix ไม่มีจุด ตามรูปแบบที่เก็บใน HOSxP เช่น `I63`) · `NCD_DCHSTTS_DEAD` (08,09)

**เกณฑ์และเป้าหมาย** — `NCD_INR_LOW` (2.0) · `NCD_INR_HIGH` (3.0) · `NCD_TTR_TARGET` (65) · `NCD_HBA1C_TARGET` (7) ·
`NCD_TARGET_HT_CONTROL` (60) · `NCD_TARGET_DM_CONTROL` (40) · `NCD_TARGET_FOLLOWUP` (90) · `NCD_TARGET_INR_IN_RANGE` (75) ·
ชะลอไตเสื่อม: `NCD_CKD_HB_MIN` (10) · `NCD_CKD_HCT_MIN` (30) · `NCD_CKD_DM_HBA1C_TARGET` (7) · `NCD_TARGET_CKD_ACEI_ARB` (60) · `NCD_TARGET_CKD_ANEMIA` (60) · `NCD_TARGET_CKD_DM_A1C` (40) · `NCD_READMIT_DAYS` (28) · เป้า HDC eGFR ลดลง <5/ปี `NCD_TARGET_CKD_EGFR` (66)
DM remission: `NCD_PP_REMISSION` (1I20 = รหัส pp_special_type ของ NCDs remission clinic) · `NCD_DRUG_DM` (รหัสยาลดน้ำตาลทุกชนิด รวมอินซูลินในตึก — ค่าเริ่มต้นเป็นรหัสของ รพ.วังน้ำเขียว **รพ. อื่นต้องตั้งใหม่**) ·
`NCD_REMISSION_HBA1C` (6.5) · `NCD_REMISSION_MIN_DAYS` (90) · `NCD_REMISSION_MAX_DAYS` (180) · `NCD_TARGET_DM_REMISSION` (10)
เกณฑ์เบิกงบ DM Remission: `NCD_CLAIM_LIFESTYLE_DAYS` (180) · `NCD_CLAIM_DRUGFREE_DAYS` (90) · `NCD_CLAIM_PAIR_MIN_DAYS` (90) ·
`NCD_CLAIM_PAIR_MAX_DAYS` (0 = ไม่จำกัด) · `NCD_CLAIM_MAINT_MIN_DAYS` (90) · `NCD_CLAIM_MAINT_MAX_DAYS` (180) · `NCD_CLAIM_SUCCESS_BAHT` (4000) · `NCD_CLAIM_MAINT_BAHT` (2000)
เป็นค่าเริ่มต้นของ รพ.วังน้ำเขียว — ปรับตามเป้าหมายของ รพ. ท่าน

## 4. ความเป็นส่วนตัวและความปลอดภัย
- SQL ทุกคำสั่งอ่านอย่างเดียวและส่งค่าผ่านพารามิเตอร์ · ไม่เก็บรหัสผ่านในไฟล์ใด ๆ ของโปรเจกต์
- หน้าแดชบอร์ด/JSON/ล็อกแสดงเฉพาะจำนวนนับ ไม่มี HN/ชื่อผู้ป่วย
- **รายชื่อผู้ป่วย** `/list/ckd/<ตัวชี้วัด>`, `/list/{dm,ht,copd,cvd,warfarin}/group?g=<กลุ่ม>` และ `/list/dm/remission?g=<สถานะ>` (HN ชื่อ อายุ ค่า lab วันมาล่าสุด) เปิดได้เฉพาะ LAN — กติกาเดียวกับ `/check`:
  ทุกที่อยู่ใน `REMOTE_ADDR`/`X-Forwarded-For`/`CF-Connecting-IP`/`X-Real-IP` ต้องเป็น private/loopback
  เข้าผ่านโดเมนสาธารณะ (Cloudflare) จะไม่เห็นลิงก์และได้ 403 โดยไม่อ่านฐาน → ใช้ที่อยู่ภายใน เช่น `http://<IP เซิร์ฟเวอร์>:<พอร์ต>/`
  หน้าส่ง `Cache-Control: no-store` · ห้ามตั้ง proxy ภายนอกที่ตัด/เขียนทับ `X-Forwarded-For`
- `/check` เปิดเฉพาะ LAN (ตรวจ `X-Forwarded-For` ด้วยเมื่ออยู่หลัง proxy)
- HDC เป็น API สาธารณะ ส่งออกเฉพาะ ชื่อตาราง/ปีงบ/รหัสจังหวัด ไม่มีข้อมูลผู้ป่วย
- ก่อนเปิดนอก LAN ให้ทบทวนว่าตัวเลขกลุ่มเล็กต้องซ่อนหรือไม่

## 5. ทดสอบ
```bash
pip install -r requirements-dev.txt
python -m pytest -q tests
# ทดสอบกับฐานจริง (อ่านอย่างเดียว) บนเครื่องที่ต่อ HOSxP ได้
NCD_LIVE=1 python -m pytest -q tests/live
```

## 6. ข้อจำกัดที่ต้องรู้
- จำนวนผู้ป่วย CKD ของแอปมากกว่าตัวเลข HDC ในเขต เพราะนับจากผล eGFR ของทุกคนที่ตรวจที่ รพ. (ไม่ใช่เฉพาะทะเบียนผู้ป่วยในเขต) — ไม่ควรนำสองฝั่งมาเทียบกันตรง ๆ
- CKD และ Warfarin นิยามจากข้อมูลจริง (eGFR/รหัส N18 และการจ่ายยา) เพราะทะเบียนใน HOSxP ของ รพ.วังน้ำเขียวว่าง — ทีมคลินิกควรยืนยันนิยาม
- `clinicmember.lastvisit` และ `next_app_date` ไม่ถูกอัปเดต จึงนับ "ขาดนัด" จาก `ovst`/`oapp`
- ความหมายคอลัมน์ HDC ยังไม่ได้ยืนยันกับพจนานุกรมทางการ (`docs/hdc_columns.md`)
- รายการรหัสยา (statin, ยาต้านเกล็ดเลือด, ยาพ่น) ได้จากชื่อใน `drugitems` — ให้เภสัชกรยืนยัน
- ยังไม่รองรับโหมด BMS Marketplace
