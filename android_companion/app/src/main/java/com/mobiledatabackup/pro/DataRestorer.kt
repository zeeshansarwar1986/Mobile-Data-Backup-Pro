package com.mobiledatabackup.pro

import android.Manifest
import android.content.ContentProviderOperation
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.provider.CalendarContract
import android.provider.ContactsContract
import androidx.core.content.ContextCompat
import org.json.JSONArray

class DataRestorer(private val context: Context) {

    private fun hasPermission(permission: String): Boolean {
        return ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED
    }

    fun restoreContacts(items: JSONArray): Int {
        if (!hasPermission(Manifest.permission.WRITE_CONTACTS)) {
            throw SecurityException("WRITE_CONTACTS permission not granted on device.")
        }
        var restored = 0
        for (i in 0 until items.length()) {
            val obj = items.getJSONObject(i)
            val name = obj.optString("display_name", "")
            val phones = obj.optJSONArray("phones") ?: JSONArray()
            val emails = obj.optJSONArray("emails") ?: JSONArray()

            val ops = ArrayList<ContentProviderOperation>()
            ops.add(
                ContentProviderOperation.newInsert(ContactsContract.RawContacts.CONTENT_URI)
                    .withValue(ContactsContract.RawContacts.ACCOUNT_TYPE, null)
                    .withValue(ContactsContract.RawContacts.ACCOUNT_NAME, null)
                    .build()
            )
            if (name.isNotEmpty()) {
                ops.add(
                    ContentProviderOperation.newInsert(ContactsContract.Data.CONTENT_URI)
                        .withValueBackReference(ContactsContract.Data.RAW_CONTACT_ID, 0)
                        .withValue(
                            ContactsContract.Data.MIMETYPE,
                            ContactsContract.CommonDataKinds.StructuredName.CONTENT_ITEM_TYPE
                        )
                        .withValue(ContactsContract.CommonDataKinds.StructuredName.DISPLAY_NAME, name)
                        .build()
                )
            }
            for (p in 0 until phones.length()) {
                val num = phones.optString(p, "")
                if (num.isNotEmpty()) {
                    ops.add(
                        ContentProviderOperation.newInsert(ContactsContract.Data.CONTENT_URI)
                            .withValueBackReference(ContactsContract.Data.RAW_CONTACT_ID, 0)
                            .withValue(
                                ContactsContract.Data.MIMETYPE,
                                ContactsContract.CommonDataKinds.Phone.CONTENT_ITEM_TYPE
                            )
                            .withValue(ContactsContract.CommonDataKinds.Phone.NUMBER, num)
                            .withValue(
                                ContactsContract.CommonDataKinds.Phone.TYPE,
                                ContactsContract.CommonDataKinds.Phone.TYPE_MOBILE
                            )
                            .build()
                    )
                }
            }
            for (e in 0 until emails.length()) {
                val addr = emails.optString(e, "")
                if (addr.isNotEmpty()) {
                    ops.add(
                        ContentProviderOperation.newInsert(ContactsContract.Data.CONTENT_URI)
                            .withValueBackReference(ContactsContract.Data.RAW_CONTACT_ID, 0)
                            .withValue(
                                ContactsContract.Data.MIMETYPE,
                                ContactsContract.CommonDataKinds.Email.CONTENT_ITEM_TYPE
                            )
                            .withValue(ContactsContract.CommonDataKinds.Email.ADDRESS, addr)
                            .build()
                    )
                }
            }
            context.contentResolver.applyBatch(ContactsContract.AUTHORITY, ops)
            restored++
        }
        return restored
    }

    fun restoreCalendarEvents(items: JSONArray): Int {
        if (!hasPermission(Manifest.permission.WRITE_CALENDAR)) {
            throw SecurityException("WRITE_CALENDAR permission not granted on device.")
        }
        var restored = 0
        for (i in 0 until items.length()) {
            val obj = items.getJSONObject(i)
            val values = ContentValues().apply {
                put(CalendarContract.Events.CALENDAR_ID, obj.optLong("calendar_id", 1L))
                put(CalendarContract.Events.TITLE, obj.optString("title", "Restored Event"))
                put(CalendarContract.Events.DESCRIPTION, obj.optString("description", ""))
                put(CalendarContract.Events.EVENT_LOCATION, obj.optString("location", ""))
                put(CalendarContract.Events.DTSTART, obj.optLong("dtstart", System.currentTimeMillis()))
                put(CalendarContract.Events.DTEND, obj.optLong("dtend", System.currentTimeMillis() + 3600000L))
                put(CalendarContract.Events.EVENT_TIMEZONE, obj.optString("timezone", "UTC"))
            }
            context.contentResolver.insert(CalendarContract.Events.CONTENT_URI, values)
            restored++
        }
        return restored
    }
}
