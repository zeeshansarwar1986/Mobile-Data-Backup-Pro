package com.mobiledatabackup.pro

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.CalendarContract
import android.provider.CallLog
import android.provider.ContactsContract
import android.provider.Telephony
import androidx.core.content.ContextCompat
import androidx.documentfile.provider.DocumentFile
import org.json.JSONArray
import org.json.JSONObject

class DataExtractor(private val context: Context) {

    private fun hasPermission(permission: String): Boolean {
        return ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED
    }

    fun extractDeviceInfo(): JSONObject {
        return JSONObject().apply {
            put("manufacturer", Build.MANUFACTURER)
            put("model", Build.MODEL)
            put("brand", Build.BRAND)
            put("device", Build.DEVICE)
            put("android_release", Build.VERSION.RELEASE)
            put("sdk_int", Build.VERSION.SDK_INT)
            put("security_patch", if (Build.VERSION.SDK_INT >= 23) Build.VERSION.SECURITY_PATCH else "")
        }
    }

    fun extractContacts(): JSONArray {
        if (!hasPermission(Manifest.permission.READ_CONTACTS)) {
            throw SecurityException("READ_CONTACTS permission not granted on device.")
        }
        val list = JSONArray()
        val resolver = context.contentResolver

        // Build group ID -> title lookup map
        val groupMap = mutableMapOf<String, String>()
        resolver.query(
            ContactsContract.Groups.CONTENT_URI,
            arrayOf(ContactsContract.Groups._ID, ContactsContract.Groups.TITLE),
            null,
            null,
            null
        )?.use { gc ->
            val gidIdx = gc.getColumnIndex(ContactsContract.Groups._ID)
            val gtitleIdx = gc.getColumnIndex(ContactsContract.Groups.TITLE)
            while (gc.moveToNext()) {
                if (gidIdx >= 0 && gtitleIdx >= 0) {
                    val gid = gc.getString(gidIdx) ?: continue
                    val gtitle = gc.getString(gtitleIdx) ?: ""
                    if (gtitle.isNotEmpty()) groupMap[gid] = gtitle
                }
            }
        }

        val cursor = resolver.query(
            ContactsContract.Contacts.CONTENT_URI,
            arrayOf(
                ContactsContract.Contacts._ID,
                ContactsContract.Contacts.DISPLAY_NAME_PRIMARY
            ),
            null,
            null,
            ContactsContract.Contacts.DISPLAY_NAME_PRIMARY + " ASC"
        ) ?: return list

        cursor.use { c ->
            val idIdx = c.getColumnIndexOrThrow(ContactsContract.Contacts._ID)
            val nameIdx = c.getColumnIndexOrThrow(ContactsContract.Contacts.DISPLAY_NAME_PRIMARY)
            while (c.moveToNext()) {
                val id = c.getString(idIdx)
                val name = c.getString(nameIdx) ?: ""
                val phones = JSONArray()
                val emails = JSONArray()
                val groups = JSONArray()
                var photoBase64 = ""

                resolver.query(
                    ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                    arrayOf(ContactsContract.CommonDataKinds.Phone.NUMBER),
                    "${ContactsContract.CommonDataKinds.Phone.CONTACT_ID} = ?",
                    arrayOf(id),
                    null
                )?.use { pc ->
                    val numIdx = pc.getColumnIndexOrThrow(ContactsContract.CommonDataKinds.Phone.NUMBER)
                    while (pc.moveToNext()) {
                        phones.put(pc.getString(numIdx) ?: "")
                    }
                }

                resolver.query(
                    ContactsContract.CommonDataKinds.Email.CONTENT_URI,
                    arrayOf(ContactsContract.CommonDataKinds.Email.ADDRESS),
                    "${ContactsContract.CommonDataKinds.Email.CONTACT_ID} = ?",
                    arrayOf(id),
                    null
                )?.use { ec ->
                    val addrIdx = ec.getColumnIndexOrThrow(ContactsContract.CommonDataKinds.Email.ADDRESS)
                    while (ec.moveToNext()) {
                        emails.put(ec.getString(addrIdx) ?: "")
                    }
                }

                // Contact groups where available
                resolver.query(
                    ContactsContract.Data.CONTENT_URI,
                    arrayOf(ContactsContract.CommonDataKinds.GroupMembership.GROUP_ROW_ID),
                    "${ContactsContract.Data.CONTACT_ID} = ? AND ${ContactsContract.Data.MIMETYPE} = ?",
                    arrayOf(id, ContactsContract.CommonDataKinds.GroupMembership.CONTENT_ITEM_TYPE),
                    null
                )?.use { mc ->
                    val rowIdx = mc.getColumnIndex(ContactsContract.CommonDataKinds.GroupMembership.GROUP_ROW_ID)
                    while (mc.moveToNext()) {
                        if (rowIdx >= 0) {
                            val gid = mc.getString(rowIdx) ?: continue
                            groups.put(groupMap[gid] ?: gid)
                        }
                    }
                }

                // Contact photo where permitted
                resolver.query(
                    ContactsContract.Data.CONTENT_URI,
                    arrayOf(ContactsContract.CommonDataKinds.Photo.PHOTO),
                    "${ContactsContract.Data.CONTACT_ID} = ? AND ${ContactsContract.Data.MIMETYPE} = ?",
                    arrayOf(id, ContactsContract.CommonDataKinds.Photo.CONTENT_ITEM_TYPE),
                    null
                )?.use { phc ->
                    val pIdx = phc.getColumnIndex(ContactsContract.CommonDataKinds.Photo.PHOTO)
                    if (phc.moveToFirst() && pIdx >= 0) {
                        val bytes = phc.getBlob(pIdx)
                        if (bytes != null && bytes.isNotEmpty()) {
                            photoBase64 = android.util.Base64.encodeToString(bytes, android.util.Base64.NO_WRAP)
                        }
                    }
                }

                list.put(
                    JSONObject().apply {
                        put("id", id)
                        put("display_name", name)
                        put("phones", phones)
                        put("emails", emails)
                        put("groups", groups)
                        if (photoBase64.isNotEmpty()) {
                            put("photo_base64", photoBase64)
                        }
                    }
                )
            }
        }
        return list
    }

    fun extractCallLogs(): JSONArray {
        if (!hasPermission(Manifest.permission.READ_CALL_LOG)) {
            throw SecurityException("READ_CALL_LOG permission not granted on device.")
        }
        val list = JSONArray()
        val isoFmt = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US).apply {
            timeZone = java.util.TimeZone.getTimeZone("UTC")
        }
        val cursor = context.contentResolver.query(
            CallLog.Calls.CONTENT_URI,
            arrayOf(
                CallLog.Calls.NUMBER,
                CallLog.Calls.CACHED_NAME,
                CallLog.Calls.TYPE,
                CallLog.Calls.DATE,
                CallLog.Calls.DURATION
            ),
            null,
            null,
            CallLog.Calls.DATE + " DESC"
        ) ?: return list

        cursor.use { c ->
            val numIdx = c.getColumnIndexOrThrow(CallLog.Calls.NUMBER)
            val nameIdx = c.getColumnIndexOrThrow(CallLog.Calls.CACHED_NAME)
            val typeIdx = c.getColumnIndexOrThrow(CallLog.Calls.TYPE)
            val dateIdx = c.getColumnIndexOrThrow(CallLog.Calls.DATE)
            val durIdx = c.getColumnIndexOrThrow(CallLog.Calls.DURATION)
            while (c.moveToNext()) {
                val dateMs = c.getLong(dateIdx)
                val callType = c.getInt(typeIdx)
                val typeLabel = when (callType) {
                    CallLog.Calls.INCOMING_TYPE -> "incoming"
                    CallLog.Calls.OUTGOING_TYPE -> "outgoing"
                    CallLog.Calls.MISSED_TYPE -> "missed"
                    CallLog.Calls.REJECTED_TYPE -> "rejected"
                    CallLog.Calls.BLOCKED_TYPE -> "blocked"
                    CallLog.Calls.VOICEMAIL_TYPE -> "voicemail"
                    else -> "other"
                }
                list.put(
                    JSONObject().apply {
                        put("number", c.getString(numIdx) ?: "")
                        put("cached_name", c.getString(nameIdx) ?: "")
                        put("type", callType)
                        put("type_label", typeLabel)
                        put("date_ms", dateMs)
                        put("date_iso", isoFmt.format(java.util.Date(dateMs)))
                        put("duration_sec", c.getLong(durIdx))
                    }
                )
            }
        }
        return list
    }

    fun isDefaultSmsApp(): Boolean {
        val defaultPkg = Telephony.Sms.getDefaultSmsPackage(context)
        return defaultPkg == context.packageName
    }

    fun extractSms(): JSONArray {
        if (!hasPermission(Manifest.permission.READ_SMS)) {
            throw SecurityException(
                "READ_SMS permission not granted or restricted by Android distribution policy."
            )
        }
        val list = JSONArray()
        val isoFmt = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US).apply {
            timeZone = java.util.TimeZone.getTimeZone("UTC")
        }
        val cursor = context.contentResolver.query(
            Telephony.Sms.CONTENT_URI,
            arrayOf(
                Telephony.Sms.ADDRESS,
                Telephony.Sms.BODY,
                Telephony.Sms.DATE,
                Telephony.Sms.TYPE,
                Telephony.Sms.READ
            ),
            null,
            null,
            Telephony.Sms.DATE + " DESC"
        ) ?: return list

        cursor.use { c ->
            val addrIdx = c.getColumnIndexOrThrow(Telephony.Sms.ADDRESS)
            val bodyIdx = c.getColumnIndexOrThrow(Telephony.Sms.BODY)
            val dateIdx = c.getColumnIndexOrThrow(Telephony.Sms.DATE)
            val typeIdx = c.getColumnIndexOrThrow(Telephony.Sms.TYPE)
            val readIdx = c.getColumnIndexOrThrow(Telephony.Sms.READ)
            while (c.moveToNext()) {
                val dateMs = c.getLong(dateIdx)
                val msgType = c.getInt(typeIdx)
                val typeLabel = when (msgType) {
                    Telephony.Sms.MESSAGE_TYPE_INBOX -> "inbox"
                    Telephony.Sms.MESSAGE_TYPE_SENT -> "sent"
                    Telephony.Sms.MESSAGE_TYPE_DRAFT -> "draft"
                    Telephony.Sms.MESSAGE_TYPE_OUTBOX -> "outbox"
                    Telephony.Sms.MESSAGE_TYPE_FAILED -> "failed"
                    Telephony.Sms.MESSAGE_TYPE_QUEUED -> "queued"
                    else -> "other"
                }
                list.put(
                    JSONObject().apply {
                        put("address", c.getString(addrIdx) ?: "")
                        put("body", c.getString(bodyIdx) ?: "")
                        put("date_ms", dateMs)
                        put("date_iso", isoFmt.format(java.util.Date(dateMs)))
                        put("type", msgType)
                        put("type_label", typeLabel)
                        put("read", c.getInt(readIdx) == 1)
                    }
                )
            }
        }
        return list
    }

    fun extractCalendarEvents(): JSONArray {
        if (!hasPermission(Manifest.permission.READ_CALENDAR)) {
            throw SecurityException("READ_CALENDAR permission not granted on device.")
        }
        val list = JSONArray()
        val cursor = context.contentResolver.query(
            CalendarContract.Events.CONTENT_URI,
            arrayOf(
                CalendarContract.Events._ID,
                CalendarContract.Events.CALENDAR_ID,
                CalendarContract.Events.TITLE,
                CalendarContract.Events.DESCRIPTION,
                CalendarContract.Events.EVENT_LOCATION,
                CalendarContract.Events.DTSTART,
                CalendarContract.Events.DTEND,
                CalendarContract.Events.EVENT_TIMEZONE
            ),
            null,
            null,
            CalendarContract.Events.DTSTART + " ASC"
        ) ?: return list

        cursor.use { c ->
            while (c.moveToNext()) {
                list.put(
                    JSONObject().apply {
                        put("id", c.getLong(0))
                        put("calendar_id", c.getLong(1))
                        put("title", c.getString(2) ?: "")
                        put("description", c.getString(3) ?: "")
                        put("location", c.getString(4) ?: "")
                        put("dtstart", c.getLong(5))
                        put("dtend", c.getLong(6))
                        put("timezone", c.getString(7) ?: "UTC")
                    }
                )
            }
        }
        return list
    }

    fun extractInstalledApps(): JSONArray {
        val list = JSONArray()
        val pm = context.packageManager
        val packages = pm.getInstalledApplications(PackageManager.GET_META_DATA)
        for (app in packages) {
            val pkgInfo = try {
                pm.getPackageInfo(app.packageName, 0)
            } catch (_: Exception) {
                null
            }
            val versionName = pkgInfo?.versionName ?: ""
            val versionCode = if (pkgInfo != null && Build.VERSION.SDK_INT >= 28) {
                pkgInfo.longVersionCode
            } else {
                @Suppress("DEPRECATION")
                pkgInfo?.versionCode?.toLong() ?: 0L
            }
            val apkSize = try {
                val src = app.sourceDir
                if (!src.isNullOrEmpty()) java.io.File(src).length() else 0L
            } catch (_: Exception) {
                0L
            }
            list.put(
                JSONObject().apply {
                    put("package", app.packageName)
                    put("label", pm.getApplicationLabel(app).toString())
                    put("version_name", versionName)
                    put("version_code", versionCode)
                    put("apk_size_bytes", apkSize)
                    put("source_dir", app.sourceDir ?: "")
                    put("is_system", (app.flags and android.content.pm.ApplicationInfo.FLAG_SYSTEM) != 0)
                }
            )
        }
        return list
    }

    fun extractSafDocuments(treeUris: List<String>, maxItems: Int = 500): JSONArray {
        val list = JSONArray()
        for (uriStr in treeUris) {
            val root = DocumentFile.fromTreeUri(context, Uri.parse(uriStr)) ?: continue
            collectSafRecursive(root, "", list, maxItems)
            if (list.length() >= maxItems) break
        }
        return list
    }

    private fun collectSafRecursive(
        dir: DocumentFile,
        prefix: String,
        out: JSONArray,
        maxItems: Int
    ) {
        if (out.length() >= maxItems) return
        for (child in dir.listFiles()) {
            if (out.length() >= maxItems) break
            val name = child.name ?: continue
            val rel = if (prefix.isEmpty()) name else "$prefix/$name"
            if (child.isDirectory) {
                collectSafRecursive(child, rel, out, maxItems)
            } else if (child.isFile) {
                out.put(
                    JSONObject().apply {
                        put("relative_path", rel)
                        put("uri", child.uri.toString())
                        put("mime_type", child.type ?: "application/octet-stream")
                        put("size_bytes", child.length())
                        put("last_modified_ms", child.lastModified())
                    }
                )
            }
        }
    }
}
