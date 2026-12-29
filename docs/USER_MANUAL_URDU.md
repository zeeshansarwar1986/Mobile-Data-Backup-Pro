# موبائل ڈیٹا بیک اپ پرو (Mobile Data Backup Pro) — صارف گائیڈ (اردو)

## 1. تعارف
**Mobile Data Backup Pro** ایک محفوظ ونڈوز ڈیسک ٹاپ ایپلیکیشن ہے جو آپ کے اینڈرائیڈ اسمارٹ فون سے USB ڈیٹا کیبل کے ذریعے تصاویر، ویڈیوز، دستاویزات، آڈیو، واٹس ایپ میڈیا، کانٹیکٹس، SMS، کال ہسٹری اور انسٹال شدہ ایپس کا مکمل اور **AES-256-GCM** انکرپٹڈ بیک اپ بناتی ہے۔

---

## 2. ونڈوز پر انسٹالیشن اور پہلا سیٹ اپ
1. ونڈوز انسٹالر `MobileDataBackupPro_Setup_1.0.0.exe` چلائیں اور انسٹالیشن مکمل کریں۔
2. پہلی بار ایپ کھولنے پر **First-Run Setup Wizard** کھلے گا:
   - بیک اپ محفوظ کرنے کے لیے فولڈر منتخب کریں (ڈیفالٹ: `Documents\MobileDataBackupPro\`)۔
   - چیک کریں کہ **ADB Platform Tools** دستیاب ہے۔
   - **AES-256-GCM Encryption** اور **Duplicate Detection** آن رکھیں۔

---

## 3. اینڈرائیڈ فون کو USB سے جوڑنے کا طریقہ
1. اپنے فون کی **Settings → About Phone** میں جائیں اور **Build Number** پر 7 بار ٹیپ کریں تاکہ Developer Options فعال ہو جائیں۔
2. **Settings → Developer Options** میں جا کر **USB Debugging** آن کریں۔
3. فون کو USB ڈیٹا کیبل سے کمپیوٹر کے ساتھ جوڑیں اور فون کی اسکرین پر **Allow USB Debugging** کی اجازت دیں۔
4. اگر آپ صرف تصاویر یا دستاویزات کا بیک اپ چاہتے ہیں اور USB Debugging بند ہے تو فون پر USB موڈ کو **File Transfer (MTP)** پر رکھیں۔

---

## 4. اینڈرائیڈ کمپینئن ایپ (Android Companion App) کا استعمال
Contacts، SMS، Call History اور Calendar کے محفوظ بیک اپ کے لیے اینڈرائیڈ کمپینئن ایپ ضروری ہے:
1. ڈیسک ٹاپ ایپ میں **Connect Device** پر جائیں اور **Install & Launch Companion APK** پر کلک کریں۔
2. فون پر ایپ کھلنے کے بعد:
   - **Grant Backup Permissions** پر کلک کر کے مطلوبہ اجازتیں دیں۔
   - مخصوص فولڈرز کے لیے **Authorize Folder (Storage Access Framework)** استعمال کریں۔
   - **Authorize USB Backup & Restore** سوئچ آن کریں اور **Start USB Backup Bridge** دبائیں۔

---

## 5. بیک اپ بنانے کا طریقہ
1. بائیں جانب مینو سے **Smart Backup**، **Full Backup** یا **Selective Backup** منتخب کریں۔
2. مطلوبہ ڈیٹا کیٹیگریز (مثلاً Photos & Videos، Documents، Contacts، SMS، Call History، Audio & Music، WhatsApp Media، Applications) منتخب کریں۔
3. **Incremental Backup** (صرف نئی یا تبدیل شدہ فائلیں) اور **Encrypt Backup Vault (AES-256-GCM)** منتخب کر کے مضبوط پاس ورڈ درج کریں۔
4. **Authorize & Start Backup** پر کلک کریں اور صارف کی اجازت (Consent Dialog) کی تصدیق کریں۔
5. بیک اپ مکمل ہونے پر سسٹم خودکار طریقے سے **SHA-256 اور AES-256-GCM** کی تصدیق کرے گا۔

---

## 6. ریسٹور سینٹر (Restore Center) اور تصدیق
1. بائیں مینو سے **Restore Center** کھولیں۔
2. پرانے بیک اپس کی فہرست میں سے مطلوبہ بیک اپ منتخب کریں۔
3. نیچے موجود فہرست میں سے تمام یا صرف چند منتخب فائلیں چیک کریں۔
4. **Verify Integrity** سے فائلوں کی صحت چیک کریں، **Decrypt & Export Selected** سے کمپیوٹر پر نکالیں، یا **Restore Selected to Device** سے فون پر واپس منتقل کریں۔
   - *نوٹ:* ایپ آپ کی اجازت کے بغیر فون یا کمپیوٹر پر پہلے سے موجود کسی فائل کو overwrite نہیں کرتی۔
   - *اینڈرائیڈ پابندی:* اینڈرائیڈ سیکیورٹی پالیسی کے تحت SMS اور Call History کو براہِ راست لکھنے کی بجائے `/sdcard/Download/MobileDataBackupPro_Restore/` میں JSON آرکائیو کے طور پر محفوظ کیا جاتا ہے، جبکہ واٹس ایپ کے نجی انکرپٹڈ ڈیٹابیس کی بجائے صرف صارف کے لیے قابلِ رسائی واٹس ایپ میڈیا کا بیک اپ لیا جاتا ہے۔

---

## 7. رپورٹس اور سیکیورٹی سینٹر
- **Reports** میں جا کر آپ بیک اپ کی مکمل رپورٹ **PDF، CSV، JSON اور HTML** فارمیٹ میں محفوظ کر سکتے ہیں۔
- **Security Center** میں آپ تمام انکرپٹڈ والٹس کی حالت، صارف کی اجازت کے ریکارڈ (Consent Logs) اور آڈٹ ٹریل دیکھ سکتے ہیں۔
- **Settings** سے آپ اپنا SQLite ڈیٹابیس بیک اپ کر سکتے ہیں اور بیک اپ فولڈر تبدیل کر سکتے ہیں۔
