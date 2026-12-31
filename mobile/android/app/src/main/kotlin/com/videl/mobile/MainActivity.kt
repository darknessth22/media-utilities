package com.videl.mobile

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.graphics.Matrix
import android.media.ExifInterface
import android.media.MediaMetadataRetriever
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.webkit.CookieManager
import androidx.core.content.FileProvider
import java.io.ByteArrayOutputStream
import java.io.File
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.BarcodeFormat
import com.google.zxing.LuminanceSource
import com.google.zxing.MultiFormatReader
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.multi.GenericMultipleBarcodeReader

class MainActivity : FlutterActivity() {
    private val methodCh = "videl/python"
    private val eventCh = "videl/python/events"
    private val shareCh = "videl/share"
    private var eventSink: EventChannel.EventSink? = null
    private var pendingSharedText: String? = null
    private var igLoginResult: MethodChannel.Result? = null

    companion object {
        private const val IG_LOGIN = 7301

        /** Instagram's cookies from the sign-in screen, "name=value; ...", or "". */
        fun igCookies(): String =
            CookieManager.getInstance().getCookie("https://www.instagram.com") ?: ""
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == IG_LOGIN) {
            igLoginResult?.success(resultCode == RESULT_OK)
            igLoginResult = null
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        pendingSharedText = extractSharedText(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val txt = extractSharedText(intent) ?: return
        pendingSharedText = txt
        runOnUiThread {
            flutterEngine?.dartExecutor?.binaryMessenger?.let { msg ->
                MethodChannel(msg, shareCh).invokeMethod("shared", txt)
            }
        }
    }

    private fun extractSharedText(intent: Intent?): String? {
        if (intent == null) return null
        return when (intent.action) {
            Intent.ACTION_SEND -> intent.getStringExtra(Intent.EXTRA_TEXT)
            Intent.ACTION_VIEW -> intent.dataString
            else -> null
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, shareCh)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "get_pending" -> {
                        result.success(pendingSharedText)
                        pendingSharedText = null
                    }
                    else -> result.notImplemented()
                }
            }

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, methodCh)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    // HEIC/HEIF photos: the Dart image package can't read them, Android can
                    // (and applies the photo's rotation). Writes a JPG or PNG.
                    "image_convert" -> {
                        val src = call.argument<String>("src") ?: ""
                        val out = call.argument<String>("out") ?: ""
                        val png = call.argument<String>("format") == "png"
                        Thread {
                            try {
                                val bmp = ImageDecoder.decodeBitmap(ImageDecoder.createSource(File(src))) { d, _, _ ->
                                    d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE   // compress() needs it in memory
                                }
                                File(out).outputStream().use {
                                    bmp.compress(if (png) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG, 92, it)
                                }
                                bmp.recycle()
                                runOnUiThread { result.success(out) }
                            } catch (t: Throwable) {
                                runOnUiThread { result.error("IMG", "Couldn't read this picture: ${t.message}", null) }
                            }
                        }.start()
                    }
                    // A small JPEG frame for the multi-file lists (file_batch.dart); null if unreadable.
                    "video_thumb" -> {
                        val path = call.argument<String>("path") ?: ""
                        val size = call.argument<Int>("size") ?: 240
                        Thread {
                            val bytes = try {
                                val r = MediaMetadataRetriever()
                                try {
                                    r.setDataSource(path)
                                    r.getScaledFrameAtTime(-1, MediaMetadataRetriever.OPTION_CLOSEST_SYNC, size, size)?.let { bmp ->
                                        val out = ByteArrayOutputStream()
                                        bmp.compress(Bitmap.CompressFormat.JPEG, 80, out)
                                        bmp.recycle()
                                        out.toByteArray()
                                    }
                                } finally {
                                    r.release()
                                }
                            } catch (t: Throwable) {
                                null
                            }
                            runOnUiThread { result.success(bytes) }
                        }.start()
                    }
                    "ig_signed_in" -> result.success(igCookies().contains("sessionid="))
                    "ig_sign_in" -> {
                        igLoginResult?.success(false)
                        igLoginResult = result
                        @Suppress("DEPRECATION")
                        startActivityForResult(Intent(this, InstagramLoginActivity::class.java), IG_LOGIN)
                    }
                    "ig_sign_out" -> CookieManager.getInstance().removeAllCookies {
                        CookieManager.getInstance().flush()
                        result.success(true)
                    }
                    // Pro: the license is bound to a hash of this (videl_pro_mobile).
                    "android_id" -> result.success(
                        Settings.Secure.getString(contentResolver, Settings.Secure.ANDROID_ID)
                    )
                    "fg_start" -> {
                        DownloadService.start(applicationContext)
                        result.success(true)
                    }
                    "fg_stop" -> {
                        DownloadService.stop(applicationContext)
                        result.success(true)
                    }
                    "fg_update" -> {
                        val title = call.argument<String>("title") ?: "Videl"
                        val text = call.argument<String>("text") ?: ""
                        val pct = call.argument<Int>("pct") ?: -1
                        DownloadService.update(title, text, pct)
                        result.success(true)
                    }
                    "media_scan" -> {
                        val path = call.argument<String>("path") ?: ""
                        // Only scan. Inserting a MediaStore row as well made Android
                        // create a second, separate file with the same name, so every
                        // save showed twice in the gallery. The app writes real files
                        // (all-files access); scanning indexes them where they are.
                        MediaScannerConnection.scanFile(
                            applicationContext, arrayOf(path), null
                        ) { _, _ -> }
                        result.success(true)
                    }
                    // QR Generator: module rows ("0"/"1" lines) from segno; "" = too long.
                    "qr_matrix" -> {
                        val text = call.argument<String>("text") ?: ""
                        val level = call.argument<String>("level") ?: "m"
                        Thread {
                            try {
                                val res = Python.getInstance().getModule("videl_qr")
                                    .callAttr("matrix", text, level).toString()
                                runOnUiThread { result.success(res) }
                            } catch (t: Throwable) {
                                runOnUiThread { result.error("PY", t.message, null) }
                            }
                        }.start()
                    }
                    // QR Read: every QR code in a picture (zxing core), [] when none.
                    "qr_decode" -> {
                        val path = call.argument<String>("path") ?: ""
                        Thread {
                            try {
                                val res = qrDecode(path)
                                runOnUiThread { result.success(res) }
                            } catch (t: Throwable) {
                                runOnUiThread { result.error("QR", t.message, null) }
                            }
                        }.start()
                    }
                    // QR Image upload: a copy without EXIF/XMP/comments, rotation applied
                    // to the pixels. format = jpeg | png | webp (GIF is never passed).
                    "strip_metadata" -> {
                        val src = call.argument<String>("src") ?: ""
                        val out = call.argument<String>("out") ?: ""
                        val format = call.argument<String>("format") ?: "jpeg"
                        Thread {
                            try {
                                stripMetadata(src, out, format)
                                runOnUiThread { result.success(out) }
                            } catch (t: Throwable) {
                                runOnUiThread { result.error("IMG", "Couldn't read this picture: ${t.message}", null) }
                            }
                        }.start()
                    }
                    // Share sheet for a file in the app's cache dir (file_provider_paths).
                    "share_file" -> {
                        val path = call.argument<String>("path") ?: ""
                        val mime = call.argument<String>("mime") ?: "*/*"
                        try {
                            val uri = FileProvider.getUriForFile(
                                applicationContext, "${applicationContext.packageName}.fileprovider", File(path)
                            )
                            val send = Intent(Intent.ACTION_SEND).apply {
                                type = mime
                                putExtra(Intent.EXTRA_STREAM, uri)
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            }
                            startActivity(Intent.createChooser(send, null))
                            result.success(true)
                        } catch (t: Throwable) {
                            result.error("SHARE", t.message, null)
                        }
                    }
                    "ytdlp_formats" -> {
                        val url = call.argument<String>("url") ?: ""
                        val cookies = igCookies()
                        Thread {
                            try {
                                val py = Python.getInstance()
                                val mod = py.getModule("videl_dl")
                                val res = mod.callAttr("list_formats", url, cookies).toString()
                                runOnUiThread { result.success(res) }
                            } catch (t: Throwable) {
                                runOnUiThread { result.error("PY", t.message, null) }
                            }
                        }.start()
                    }
                    "ytdlp_download" -> {
                        val url = call.argument<String>("url") ?: ""
                        val outDir = call.argument<String>("out_dir") ?: ""
                        val fmt = call.argument<String>("format") ?: "b"
                        val cookies = igCookies()
                        Thread {
                            try {
                                val py = Python.getInstance()
                                val mod = py.getModule("videl_dl")
                                val res = mod.callAttr(
                                    "download",
                                    url, outDir, fmt,
                                    object {
                                        @Suppress("unused")
                                        fun on_progress(pct: Double, speed: String) {
                                            runOnUiThread {
                                                eventSink?.success(
                                                    mapOf("pct" to pct, "speed" to speed)
                                                )
                                            }
                                        }
                                    },
                                    cookies
                                )
                                runOnUiThread { result.success(res.toString()) }
                            } catch (t: Throwable) {
                                runOnUiThread { result.error("PY", t.message, null) }
                            }
                        }.start()
                    }
                    "install_apk" -> {
                        val path = call.argument<String>("path") ?: ""
                        val file = File(path)
                        if (!file.exists()) {
                            result.error("NOT_FOUND", "APK not found: $path", null)
                            return@setMethodCallHandler
                        }
                        try {
                            val uri: Uri = FileProvider.getUriForFile(
                                applicationContext,
                                "${applicationContext.packageName}.fileprovider",
                                file
                            )
                            val intent = Intent(Intent.ACTION_INSTALL_PACKAGE).apply {
                                setDataAndType(uri, "application/vnd.android.package-archive")
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            }
                            startActivity(intent)
                            result.success(true)
                        } catch (t: Throwable) {
                            result.error("INSTALL_ERR", t.message, null)
                        }
                    }
                    else -> result.notImplemented()
                }
            }

        EventChannel(flutterEngine.dartExecutor.binaryMessenger, eventCh)
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(args: Any?, sink: EventChannel.EventSink?) { eventSink = sink }
                override fun onCancel(args: Any?) { eventSink = null }
            })
    }

    /** Decoded texts of every QR code in the picture, normal then inverted (light on dark). */
    private fun qrDecode(path: String): List<String> {
        val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(path, opts)
        var sample = 1
        // ponytail: caps at ~3000 px; a tiny code in a huge photo may need tiling.
        while (maxOf(opts.outWidth, opts.outHeight) / sample > 3000) sample *= 2
        val bmp = BitmapFactory.decodeFile(path, BitmapFactory.Options().apply { inSampleSize = sample })
            ?: throw IllegalArgumentException("Couldn't read this picture")
        val px = IntArray(bmp.width * bmp.height)
        bmp.getPixels(px, 0, bmp.width, 0, 0, bmp.width, bmp.height)
        val src: LuminanceSource = RGBLuminanceSource(bmp.width, bmp.height, px)
        bmp.recycle()
        val reader = MultiFormatReader().apply {
            setHints(mapOf(
                DecodeHintType.POSSIBLE_FORMATS to listOf(BarcodeFormat.QR_CODE),
                DecodeHintType.TRY_HARDER to true,
            ))
        }
        for (s in listOf(src, src.invert())) {
            val found = try {
                GenericMultipleBarcodeReader(reader).decodeMultiple(BinaryBitmap(HybridBinarizer(s)))
            } catch (e: com.google.zxing.NotFoundException) {
                null
            }
            if (!found.isNullOrEmpty()) return found.map { it.text }.distinct()
        }
        return emptyList()
    }

    /** Re-encode [src] to [out] with the EXIF orientation applied and no metadata kept. */
    private fun stripMetadata(src: String, out: String, format: String) {
        var bmp = BitmapFactory.decodeFile(src) ?: throw IllegalArgumentException("unreadable")
        val o = try {
            ExifInterface(src).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
        } catch (t: Throwable) {
            ExifInterface.ORIENTATION_NORMAL
        }
        val m = Matrix()
        when (o) {
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> m.setScale(-1f, 1f)
            ExifInterface.ORIENTATION_ROTATE_180 -> m.setRotate(180f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> m.setScale(1f, -1f)
            ExifInterface.ORIENTATION_TRANSPOSE -> { m.setRotate(90f); m.postScale(-1f, 1f) }
            ExifInterface.ORIENTATION_ROTATE_90 -> m.setRotate(90f)
            ExifInterface.ORIENTATION_TRANSVERSE -> { m.setRotate(-90f); m.postScale(-1f, 1f) }
            ExifInterface.ORIENTATION_ROTATE_270 -> m.setRotate(270f)
        }
        if (!m.isIdentity) {
            val r = Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, m, true)
            if (r !== bmp) bmp.recycle()
            bmp = r
        }
        // Bitmap.compress writes pixels only: no EXIF, XMP or comments.
        @Suppress("DEPRECATION")
        val fmt = when (format) {
            "png" -> Bitmap.CompressFormat.PNG
            "webp" -> if (android.os.Build.VERSION.SDK_INT >= 30) Bitmap.CompressFormat.WEBP_LOSSY else Bitmap.CompressFormat.WEBP
            else -> Bitmap.CompressFormat.JPEG
        }
        File(out).outputStream().use { if (!bmp.compress(fmt, 92, it)) throw IllegalStateException("encode failed") }
        bmp.recycle()
    }
}
