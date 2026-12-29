package com.mobiledatabackup.pro.workers

import android.content.Context
import android.net.Uri
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.mobiledatabackup.pro.data.CompanionDatabase
import java.util.concurrent.TimeUnit

class ScheduledHousekeepingWorker(
    appContext: Context,
    params: WorkerParameters
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val db = CompanionDatabase.getInstance(applicationContext)
        val dao = db.dao()

        // 1. Prune backup session logs older than 30 days
        val cutoffMs = System.currentTimeMillis() - TimeUnit.DAYS.toMillis(30)
        dao.pruneOldSessions(cutoffMs)

        // 2. Verify persisted SAF URI permissions are still valid
        val persistedUris = applicationContext.contentResolver.persistedUriPermissions
            .map { it.uri.toString() }
            .toSet()

        for (grant in dao.getAllSafGrants()) {
            if (!persistedUris.contains(grant.treeUri)) {
                dao.deleteSafGrant(grant.treeUri)
            } else {
                // Touch URI check
                Uri.parse(grant.treeUri)
            }
        }

        return Result.success()
    }

    companion object {
        private const val WORK_NAME = "mdbp_scheduled_housekeeping"

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<ScheduledHousekeepingWorker>(
                12, TimeUnit.HOURS
            ).build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                WORK_NAME,
                ExistingPeriodicWorkPolicy.KEEP,
                request
            )
        }
    }
}
