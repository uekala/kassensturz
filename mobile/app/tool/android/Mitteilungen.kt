package __PACKAGE__

import android.Manifest
import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.os.Build
import android.os.PersistableBundle
import android.provider.Settings
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodChannel
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import javax.net.ssl.HttpsURLConnection
import kotlin.concurrent.thread
import org.json.JSONException
import org.json.JSONObject

/**
 * Mitteilungen ohne fremden Dienst: Android weckt die App etwa alle 15 Minuten, sie fragt den eigenen
 * Kassensturz-Server nach Neuem und zeigt es an. Gespeichert werden nur die Adressen, der Schlüssel (er darf
 * beim Server nur Mitteilungen lesen und eine Frage nach der Kategorie beantworten) und der Stand, nie der Inhalt.
 */
object Mitteilungen {
    const val CHANNEL = "kassensturz/mitteilungen"
    private const val JOB = 4711
    private const val PERMISSION = 4712
    private const val NOTE_CHANNEL = "hinweise"
    private const val OPEN = "kassensturz.mitteilung.OEFFNEN"
    private const val TARGET = "ziel"
    private const val CHOOSE = "kassensturz.mitteilung.KATEGORIE"
    private const val NOTICE = "mitteilung"
    private const val CATEGORY = "kategorie"
    private const val NAME = "name"

    /** Android zeigt höchstens drei Knöpfe unter einer Mitteilung. */
    private const val MAX_CHOICES = 3

    /** Aufträge fürs Speichern einer Auswahl; die Nummer der Mitteilung kommt dazu. */
    private const val CHOICE_JOBS = 1_000_000
    private const val MAX_TRIES = 6
    private val ALL = setOf("bookings", "hints", "reviews")
    private const val EVERY_MS = 15 * 60 * 1000L
    private const val MAX_ANSWER = 256 * 1024
    private val amount = Regex("""(?:[−+-]\s?)?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?\s?€""")
    private var asked: MethodChannel.Result? = null
    private var channel: MethodChannel? = null
    private var target: String? = null

    private fun store(context: Context): SharedPreferences =
        context.getSharedPreferences("mitteilungen", Context.MODE_PRIVATE)

    fun attach(activity: Activity, messenger: BinaryMessenger) {
        // Nach einem Update der App oder einem erzwungenen Stopp läuft der Auftrag sonst nicht weiter.
        if (isOn(activity)) schedule(activity, replace = false)
        // Aus der Liste der offenen Apps gestartet, trägt die App noch die alte Mitteilung bei sich.
        if (activity.intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY == 0) remember(activity.intent)
        val calls = MethodChannel(messenger, CHANNEL)
        channel = calls
        calls.setMethodCallHandler { call, result ->
            when (call.method) {
                "state" -> result.success(mapOf("on" to isOn(activity), "kinds" to kinds(activity).toList()))
                "setKinds" -> {
                    val wanted = call.argument<List<String>>("kinds").orEmpty().toSet()
                    store(activity).edit().putStringSet("kinds", wanted).apply()
                    result.success(null)
                }
                // Wohin die angetippte Mitteilung führt, genau einmal.
                "takeTarget" -> {
                    result.success(target)
                    target = null
                }
                "askPermission" -> askPermission(activity, result)
                "turnOn" -> {
                    store(activity).edit()
                        .putString("url", call.argument<String>("url"))
                        .putString("internal", call.argument<String>("internal"))
                        .putString("token", call.argument<String>("token"))
                        .putLong("after", (call.argument<Number>("after") ?: 0).toLong())
                        .putBoolean("private", call.argument<Boolean>("private") ?: false)
                        .apply()
                    schedule(activity, replace = true)
                    show(activity, 0, "Benachrichtigungen sind an", "Ab jetzt meldet sich Kassensturz hier.", "overview")
                    result.success(null)
                }
                "turnOff" -> {
                    turnOff(activity)
                    result.success(null)
                }
                "setInternal" -> {
                    store(activity).edit().putString("internal", call.argument<String>("internal")).apply()
                    result.success(null)
                }
                "setPrivate" -> {
                    store(activity).edit().putBoolean("private", call.argument<Boolean>("private") ?: false).apply()
                    result.success(null)
                }
                "openSettings" -> {
                    openSettings(activity)
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun remember(intent: Intent) {
        if (intent.action == OPEN) target = intent.getStringExtra(TARGET)
    }

    /** Eine Mitteilung wurde angetippt, während die App schon lief. */
    fun opened(intent: Intent) {
        remember(intent)
        if (target != null) channel?.invokeMethod("opened", null)
    }

    private fun kinds(context: Context): Set<String> = store(context).getStringSet("kinds", null) ?: ALL

    private fun isOn(context: Context) = store(context).getString("token", null) != null

    fun turnOff(context: Context) {
        context.getSystemService(JobScheduler::class.java).cancel(JOB)
        // Die Auswahl und ob Beträge verborgen sind, bleiben gemerkt; Adressen und Schlüssel gehen.
        store(context).edit().remove("token").remove("url").remove("internal").remove("after").apply()
    }

    private fun schedule(context: Context, replace: Boolean) {
        val scheduler = context.getSystemService(JobScheduler::class.java)
        if (!replace && scheduler.getPendingJob(JOB) != null) return
        scheduler.schedule(
            JobInfo.Builder(JOB, ComponentName(context, MitteilungenJob::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(EVERY_MS)
                .setPersisted(true)
                .build(),
        )
    }

    private fun askPermission(activity: Activity, result: MethodChannel.Result) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
            activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        ) {
            result.success(activity.getSystemService(NotificationManager::class.java).areNotificationsEnabled())
            return
        }
        asked?.success(false)
        asked = result
        activity.requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), PERMISSION)
    }

    fun permissionAnswered(requestCode: Int, grantResults: IntArray) {
        if (requestCode != PERMISSION) return
        asked?.success(grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED)
        asked = null
    }

    private fun openSettings(activity: Activity) {
        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, activity.packageName)
        } else {
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
                .setData(android.net.Uri.fromParts("package", activity.packageName, null))
        }
        activity.startActivity(intent)
    }

    /** Ein Knopf unter „Welche Kategorie passt?“ wurde angetippt. Gespeichert wird in einem eigenen Auftrag. */
    fun chosen(context: Context, intent: Intent) {
        if (intent.action != CHOOSE || !isOn(context)) return
        val notice = intent.getIntExtra(NOTICE, 0)
        val name = intent.getStringExtra(NAME).orEmpty()
        show(context, notice, name, "Wird gespeichert …", "triage", quiet = true)
        val details = PersistableBundle().apply {
            putInt(NOTICE, notice)
            putLong(CATEGORY, intent.getLongExtra(CATEGORY, 0))
            putString(NAME, name)
        }
        val job = JobInfo.Builder(CHOICE_JOBS + notice, ComponentName(context, MitteilungenJob::class.java))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setExtras(details)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) job.setExpedited(true)
        val scheduler = context.getSystemService(JobScheduler::class.java)
        if (scheduler.schedule(job.build()) != JobScheduler.RESULT_SUCCESS) notSaved(context, notice)
    }

    fun isChoice(params: JobParameters) = params.jobId >= CHOICE_JOBS

    /** Schickt die Auswahl an den Server. Falsch heißt: später noch einmal versuchen. */
    fun send(context: Context, details: PersistableBundle, tries: Int): Boolean {
        val saved = store(context)
        val notice = details.getInt(NOTICE)
        val token = saved.getString("token", null)
        if (token == null) {
            notSaved(context, notice)
            return true
        }
        val body = JSONObject().put("notice", notice).put("category", details.getLong(CATEGORY)).toString()
        for (address in addresses(saved)) {
            try {
                val (status, _) = ask("$address/api/v1/notices/category", token, body)
                if (status == HttpURLConnection.HTTP_OK) {
                    show(context, notice, details.getString(NAME).orEmpty(), "Kategorie gespeichert.", "transactions", quiet = true)
                    return true
                }
                // Abgelehnt, etwa weil die Buchung inzwischen zugeordnet ist: Noch einmal schicken hilft nicht.
                if (status in 400..499 && status != 429) {
                    notSaved(context, notice)
                    return true
                }
            } catch (_: IOException) {
                continue
            }
        }
        if (tries < MAX_TRIES) return false
        notSaved(context, notice)
        return true
    }

    private fun notSaved(context: Context, notice: Int) =
        show(context, notice, "Kategorie nicht gespeichert", "Tipp hier, um die Buchung in der App zuzuordnen.", "triage")

    /** Die Adresse im Heimnetz zuerst; unterwegs antwortet sie nicht, dann die andere. */
    private fun addresses(saved: SharedPreferences) =
        listOfNotNull(saved.getString("internal", null), saved.getString("url", null)).distinct()

    /** Fragt einmal nach und zeigt, was neu ist. Läuft nicht im Hauptthread. */
    fun check(context: Context) {
        val saved = store(context)
        val token = saved.getString("token", null) ?: return
        for (address in addresses(saved)) {
            try {
                val (status, body) = ask("$address/api/v1/notices/new?after=${saved.getLong("after", 0)}", token)
                if (status == HttpURLConnection.HTTP_UNAUTHORIZED) {
                    // Das Handy wurde abgemeldet, oder die Mitteilungen sind am Server aus.
                    if (saved.getString("token", null) == token) turnOff(context)
                    return
                }
                if (status != HttpURLConnection.HTTP_OK) continue
                val answer = JSONObject(body)
                val items = answer.getJSONArray("items")
                // Inzwischen aus- oder neu eingeschaltet: Dieser Stand gilt nicht mehr.
                if (saved.getString("token", null) != token) return
                for (index in 0 until items.length()) {
                    val item = items.getJSONObject(index)
                    val kind = item.getString("kind")
                    // Eine Art, die diese App noch nicht kennt, lieber zeigen als verschlucken.
                    if (kind in ALL && kind !in kinds(context)) continue
                    show(
                        context,
                        item.getLong("id").toInt(),
                        item.getString("title"),
                        item.getString("message"),
                        item.getString("target"),
                        choices(item),
                    )
                }
                saved.edit().putLong("after", answer.getLong("after")).apply()
                return
            } catch (_: IOException) {
                continue
            } catch (_: JSONException) {
                continue
            }
        }
    }

    /** Kategorien, die der Server zur Wahl stellt; ein älterer Server schickt keine. */
    private fun choices(item: JSONObject): List<Pair<Long, String>> {
        val list = item.optJSONArray("choices") ?: return emptyList()
        return (0 until minOf(list.length(), MAX_CHOICES)).map { index ->
            val choice = list.getJSONObject(index)
            choice.getLong("id") to choice.getString("name")
        }
    }

    /** Mit ``send`` wird geschrieben (POST mit JSON), sonst gelesen. */
    private fun ask(address: String, token: String, send: String? = null): Pair<Int, String> {
        val url = URL(address)
        val connection = url.openConnection() as? HttpsURLConnection ?: throw IOException("Nur über HTTPS")
        try {
            connection.connectTimeout = 8_000
            connection.readTimeout = 15_000
            connection.instanceFollowRedirects = false
            connection.setRequestProperty("Accept", "application/json")
            connection.setRequestProperty("Authorization", "Bearer $token")
            if (send != null) {
                val bytes = send.toByteArray(Charsets.UTF_8)
                connection.requestMethod = "POST"
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.setFixedLengthStreamingMode(bytes.size)
                connection.outputStream.use { it.write(bytes) }
            }
            val status = connection.responseCode
            if (status != HttpURLConnection.HTTP_OK) return status to ""
            val bytes = connection.inputStream.use { input ->
                val out = java.io.ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    out.write(buffer, 0, count)
                    if (out.size() > MAX_ANSWER) throw IOException("Antwort zu groß")
                }
                out.toByteArray()
            }
            return status to String(bytes, Charsets.UTF_8)
        } finally {
            connection.disconnect()
        }
    }

    private fun show(
        context: Context,
        id: Int,
        title: String,
        message: String,
        target: String,
        choices: List<Pair<Long, String>> = emptyList(),
        quiet: Boolean = false,
    ) {
        val manager = context.getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(NOTE_CHANNEL, "Hinweise und neue Buchungen", NotificationManager.IMPORTANCE_DEFAULT),
            )
        }
        val hide = store(context).getBoolean("private", false)
        fun text(value: String) = if (hide) amount.replace(value, "••• €") else value
        // Die Nummer der Mitteilung hält die Ziele auseinander; sonst teilten sich alle das letzte.
        val open = PendingIntent.getActivity(
            context,
            id,
            Intent(context, MainActivity::class.java)
                .setAction(OPEN)
                .putExtra(TARGET, target)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        // Auf dem Sperrbildschirm steht ohne Entsperren nur, dass es etwas gibt.
        val locked = builder(context).setContentTitle("Kassensturz").setContentText("Neue Mitteilung").build()
        val note = builder(context)
            .setContentTitle(text(title))
            .setContentText(text(message))
            .setStyle(Notification.BigTextStyle().bigText(text(message)))
            .setContentIntent(open)
            // Ohne eigene Gruppe bündelt Android sie, und ein Tipp auf das Bündel öffnet nur die App.
            .setGroup("mitteilung-$id")
            .setAutoCancel(true)
            // Die Bestätigung einer Auswahl ersetzt die Frage, ohne noch einmal zu klingeln.
            .setOnlyAlertOnce(quiet)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setPublicVersion(locked)
        for ((index, choice) in choices.withIndex()) note.addAction(action(context, id, index, choice))
        manager.notify(id, note.build())
    }

    private fun action(context: Context, id: Int, index: Int, choice: Pair<Long, String>): Notification.Action {
        val tap = PendingIntent.getBroadcast(
            context,
            id * MAX_CHOICES + index,
            Intent(context, MitteilungenWahl::class.java)
                .setAction(CHOOSE)
                .putExtra(NOTICE, id)
                .putExtra(CATEGORY, choice.first)
                .putExtra(NAME, choice.second),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val action = Notification.Action.Builder(null, choice.second, tap)
        // Vom Sperrbildschirm aus ändert niemand etwas, ohne das Handy zu entsperren.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) action.setAuthenticationRequired(true)
        return action.build()
    }

    @Suppress("DEPRECATION")
    private fun builder(context: Context): Notification.Builder {
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(context, NOTE_CHANNEL)
        } else {
            Notification.Builder(context)
        }
        return builder.setSmallIcon(R.drawable.ic_mitteilung).setColor(0xFF2350E0.toInt())
    }
}

/** Der Auftrag, den Android regelmäßig startet, auch wenn die App zu ist. */
class MitteilungenJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        val context = applicationContext
        thread(name = "mitteilungen") {
            var again = false
            try {
                if (Mitteilungen.isChoice(params)) {
                    val counts = getSharedPreferences("mitteilungen_auswahl", Context.MODE_PRIVATE)
                    val key = params.jobId.toString()
                    // Android wartet zwischen zwei Versuchen immer länger.
                    val tries = counts.getInt(key, 0) + 1
                    again = !Mitteilungen.send(context, params.extras, tries)
                    counts.edit().apply { if (again) putInt(key, tries) else remove(key) }.apply()
                } else {
                    Mitteilungen.check(context)
                }
            } finally {
                jobFinished(params, again)
            }
        }
        return true
    }

    // Eine Auswahl darf nicht verloren gehen; der nächste Abruf kommt ohnehin.
    override fun onStopJob(params: JobParameters): Boolean = Mitteilungen.isChoice(params)
}

/** Nimmt den Tipp auf eine Kategorie entgegen, ohne die App zu öffnen. */
class MitteilungenWahl : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) = Mitteilungen.chosen(context, intent)
}
