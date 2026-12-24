package com.videl.mobile

import android.annotation.SuppressLint
import android.app.Activity
import android.os.Bundle
import android.webkit.CookieManager
import android.webkit.WebView
import android.webkit.WebViewClient

/**
 * Instagram's own sign-in page in a WebView. Stories are only shown to someone
 * signed in, so once Instagram sets its session cookie the screen closes and
 * the downloader passes that session to yt-dlp (see [MainActivity.igCookies]).
 * The password goes only to Instagram; Videl keeps the session cookies, in the
 * WebView's own storage, until the user signs out.
 */
class InstagramLoginActivity : Activity() {
    private lateinit var web: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        CookieManager.getInstance().setAcceptCookie(true)
        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView, url: String) {
                if (MainActivity.igCookies().contains("sessionid=")) {
                    CookieManager.getInstance().flush()
                    setResult(RESULT_OK)
                    finish()
                }
            }
        }
        setContentView(web)
        web.loadUrl("https://www.instagram.com/accounts/login/")
    }   // Back closes the screen: the sign-in is cancelled
}
