# موبائل ڈیٹا بیک اپ پرو — ونڈوز انسٹالیشن گائیڈ (اردو)

## 1. سسٹم کی ضروریات
- **کمپیوٹر:** Windows 10 یا Windows 11 (64-bit / x64)
- **اسمارٹ فون:** Android 8.0 (API 26) یا اس سے نیا (ADB موڈ کے لیے کم از کم Android 6.0)
- **کیبل:** معیاری USB ڈیٹا کیبل

## 2. ونڈوز انسٹالر (`MobileDataBackupPro_Setup.exe`) کے ذریعے انسٹالیشن
1. GitHub Releases سے `MobileDataBackupPro_Setup.exe` اور `MobileDataBackupPro_Setup.exe.sha256` ڈاؤن لوڈ کریں۔
2. PowerShell میں SHA-256 چیک سم کی تصدیق کریں:
   ```powershell
   Get-FileHash .\MobileDataBackupPro_Setup.exe -Algorithm SHA256
   ```
3. `MobileDataBackupPro_Setup.exe` چلائیں:
   - لائسنس معاہدہ (License Agreement) قبول کریں۔
   - انسٹالیشن فولڈر منتخب کریں (ڈیفالٹ: `C:\Program Files\Mobile Data Backup Pro\`)۔
   - چاہیں تو **Desktop Shortcut** اور **Start Menu Shortcut** منتخب کریں۔
4. ایپ لانچ ہونے پر **First-Run Setup Wizard** مکمل کریں:
   - بیک اپ ڈیٹا فولڈر: `%USERPROFILE%\Documents\MobileDataBackupPro\`
   - ایپ سیٹنگز اور SQLite ڈیٹابیس: `%LOCALAPPDATA%\MobileDataBackupPro\`

## 3. اپ گریڈ اور ان انسٹالیشن
- نیا ورژن انسٹال کرنے پر آپ کے تمام پرانے بیک اپس اور SQLite ڈیٹابیس محفوظ رہتے ہیں۔
- ان انسٹال کرنے پر بھی صارف کے بیک اپس خودکار طور پر حذف نہیں کیے جاتے جب تک کہ آپ خود اس کی تصدیق نہ کریں۔
