package com.mobiledatabackup.pro.data

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase

@Entity(tableName = "consent_audit")
data class ConsentAuditEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val operatorName: String,
    val authorized: Boolean,
    val categoriesCsv: String,
    val timestampMs: Long = System.currentTimeMillis()
)

@Entity(tableName = "backup_sessions")
data class BackupSessionEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val action: String,
    val itemCount: Int,
    val status: String,
    val sha256: String,
    val timestampMs: Long = System.currentTimeMillis()
)

@Entity(tableName = "saf_grants")
data class SafGrantEntity(
    @PrimaryKey val treeUri: String,
    val displayName: String,
    val grantedAtMs: Long = System.currentTimeMillis()
)

@Dao
interface CompanionDao {
    @Insert
    fun insertConsentAudit(entry: ConsentAuditEntity)

    @Query("SELECT * FROM consent_audit ORDER BY timestampMs DESC LIMIT 20")
    fun getRecentConsentAudits(): List<ConsentAuditEntity>

    @Insert
    fun insertBackupSession(session: BackupSessionEntity)

    @Query("SELECT * FROM backup_sessions ORDER BY timestampMs DESC LIMIT 30")
    fun getRecentBackupSessions(): List<BackupSessionEntity>

    @Query("DELETE FROM backup_sessions WHERE timestampMs < :cutoffMs")
    fun pruneOldSessions(cutoffMs: Long): Int

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    fun upsertSafGrant(grant: SafGrantEntity)

    @Query("SELECT * FROM saf_grants ORDER BY grantedAtMs DESC")
    fun getAllSafGrants(): List<SafGrantEntity>

    @Query("DELETE FROM saf_grants WHERE treeUri = :uri")
    fun deleteSafGrant(uri: String)
}

@Database(
    entities = [ConsentAuditEntity::class, BackupSessionEntity::class, SafGrantEntity::class],
    version = 1,
    exportSchema = false
)
abstract class CompanionDatabase : RoomDatabase() {
    abstract fun dao(): CompanionDao

    companion object {
        @Volatile
        private var INSTANCE: CompanionDatabase? = null

        fun getInstance(context: Context): CompanionDatabase {
            return INSTANCE ?: synchronized(this) {
                val db = Room.databaseBuilder(
                    context.applicationContext,
                    CompanionDatabase::class.java,
                    "mobile_data_backup_companion.db"
                ).build()
                INSTANCE = db
                db
            }
        }
    }
}
