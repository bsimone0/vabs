package it.vabs.app;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.ConsoleMessage;
import android.webkit.ValueCallback;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebResourceError;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Locale;

/**
 * Guscio sottile: una WebView sull'app web del PC (solo https, solo quell'indirizzo) + riconoscimento vocale di sistema
 * (la WebView non ha SpeechRecognition) + tel:/sms:/geo: aperti con le app di sistema (tocca l'utente). Niente altro.
 */
public class MainActivity extends Activity {
    static final String EXTRA_VOCE = "voce";
    private static final int REQ_MIC = 7;
    private SharedPreferences prefs;
    private WebView web;
    private SpeechRecognizer rec;
    private String dbg = "";   // ultimo errore visto dalla pagina (diagnosi senza cavo)
    private String origin = "";   // schema://host:porta della sola origine fidata
    private boolean pendingVoice = false;
    /** Schermo spento o bloccato: la pagina smette di leggere ad alta voce («Ascolta»). Con un'altra app davanti continua. */
    private final BroadcastReceiver screenOff = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent i) {
            if (web != null) web.evaluateJavascript("window.vabsScreenOff&&window.vabsScreenOff()", null);
        }
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("vabs", MODE_PRIVATE);
        pendingVoice = getIntent().getBooleanExtra(EXTRA_VOCE, false);
        registerReceiver(screenOff, new IntentFilter(Intent.ACTION_SCREEN_OFF));   // lo manda solo il sistema: nessun'altra app può usarlo
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
        String url = prefs.getString("url", "");
        if (validUrl(url) != null) openWeb(url); else askAddress("");
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        if (i.getBooleanExtra(EXTRA_VOCE, false) && web != null) web.evaluateJavascript(
                "(function(){if(window.vabsAutoParla)window.vabsAutoParla('assistente');else{var m=document.querySelector('#mic');if(m&&!document.querySelector('#mic.rec'))m.click();}})()", null);
    }

    /** Solo https con host; nient'altro (niente http, niente file:). */
    static Uri validUrl(String s) {
        if (s == null) return null;
        Uri u = Uri.parse(s.trim());
        if (u.getScheme() == null || !u.getScheme().equals("https") || u.getHost() == null || u.getHost().isEmpty()) return null;
        return u;
    }

    /** Italiano sui telefoni in italiano, inglese sugli altri. */
    private static String tr(String it, String en) { return "it".equals(Locale.getDefault().getLanguage()) ? it : en; }

    private void askAddress(String err) {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(48, 96, 48, 48);
        l.setBackgroundColor(Color.parseColor("#0a101c"));
        TextView t = new TextView(this);
        t.setTextColor(Color.WHITE);
        t.setTextSize(18);
        t.setText("V.A.B.S\n" + tr("Scrivi l'indirizzo https dell'app sul tuo PC (quello che apri nel browser, es. https://nome-pc.tailXXXX.ts.net).",
                "Type the https address of the app on your PC (the one you open in the browser, e.g. https://pc-name.tailXXXX.ts.net)."));
        l.addView(t);
        final EditText e = new EditText(this);
        e.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        e.setTextColor(Color.WHITE);
        e.setHint("https://…");
        e.setText(prefs.getString("url", ""));
        l.addView(e, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        if (!err.isEmpty()) {
            TextView x = new TextView(this);
            x.setTextColor(Color.parseColor("#ff8080"));
            x.setText(err);
            l.addView(x);
        }
        Button go = new Button(this);
        go.setText(tr("Collega", "Connect"));
        go.setOnClickListener(v -> {
            Uri u = validUrl(e.getText().toString());
            if (u == null) { Toast.makeText(this, tr("Serve un indirizzo https://…", "An https:// address is required"), Toast.LENGTH_LONG).show(); return; }
            String clean = u.getScheme() + "://" + u.getAuthority() + "/";
            prefs.edit().putString("url", clean).apply();
            openWeb(clean);
        });
        l.addView(go);
        setContentView(l);
    }

    /** La tastiera la toglie questo contenitore, una volta sola: a tutto schermo (Android 15+) la finestra resta alta intera e le WebView nuove la toglievano due volte. Se la finestra si è già accorciata qui arriva 0. */
    private View framed(View v) {
        android.widget.FrameLayout box = new android.widget.FrameLayout(this);
        box.setBackgroundColor(Color.parseColor("#0a101c"));
        box.addView(v);
        if (android.os.Build.VERSION.SDK_INT >= 30) box.setOnApplyWindowInsetsListener((b, i) -> {
            int ime = android.view.WindowInsets.Type.ime(), bars = android.view.WindowInsets.Type.systemBars(), kb = i.getInsets(ime).bottom;
            b.setPadding(0, 0, 0, kb);
            android.graphics.Insets s = i.getInsets(bars);
            return new android.view.WindowInsets.Builder(i).setInsets(ime, android.graphics.Insets.NONE)
                .setInsets(bars, kb > 0 ? android.graphics.Insets.of(s.left, s.top, s.right, 0) : s).build();   // la barra in basso è già sotto la tastiera
        });
        return box;
    }

    private void openWeb(String url) {
        Uri u = validUrl(url);
        origin = originOf(u);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.setBackgroundColor(Color.parseColor("#0a101c"));
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView v, String url, android.graphics.Bitmap icon) { seenUrl = String.valueOf(url); }

            @Override
            public void doUpdateVisitedHistory(WebView v, String url, boolean isReload) { seenUrl = String.valueOf(url); }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return route(r.getUrl());
            }

            /** Il ponte VabsNative è visibile anche agli iframe: nella WebView entra SOLO la nostra origine (sottorisorse comprese). */
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri q = r.getUrl();
                String sc = q.getScheme() == null ? "" : q.getScheme();
                if ((sc.equals("https") || sc.equals("http")) && !origin.equals(originOf(q))) {
                    dbg = "bloccata " + originOf(q) + " (attesa " + origin + ")";
                    return new WebResourceResponse("text/plain", "utf-8", 403, "Blocked", null, new java.io.ByteArrayInputStream(new byte[0]));
                }
                return null;
            }

            @Override
            public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse rr) {
                dbg = "HTTP " + rr.getStatusCode() + " " + r.getUrl().getPath();
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                seenUrl = String.valueOf(url);
                offerPort(url);   // consegna la porta del ponte SOLO alla pagina principale della nostra origine
                // pagina vuota dopo 5 s → mostra l'ultimo errore sullo schermo
                v.postDelayed(() -> v.evaluateJavascript("document.body?document.body.innerText.length:-1", r -> {
                    if (r != null && (r.equals("0") || r.equals("-1")))
                        Toast.makeText(MainActivity.this, tr("Pagina vuota. ", "Empty page. ") + (dbg.isEmpty() ? tr("nessun errore visto", "no error seen") : dbg), Toast.LENGTH_LONG).show();
                }), 5000);
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError err) {
                if (r.isForMainFrame()) askAddress(tr("Il PC non risponde (acceso? Tailscale attivo?): ", "Your PC does not answer (is it on? Tailscale active?): ") + err.getDescription());
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                if (m.messageLevel() == ConsoleMessage.MessageLevel.ERROR) dbg = "JS: " + m.message();
                return true;
            }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams params) {   // allegati (selettore di sistema, nessun permesso extra)
                if (!trusted()) { cb.onReceiveValue(null); return true; }
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                try {
                    if (params.isCaptureEnabled()) {   // «Scatta una foto»: la fotocamera di sistema scrive in una voce MediaStore nostra (nessun permesso)
                        android.content.ContentValues cv = new android.content.ContentValues();
                        cv.put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, "vabs-" + System.currentTimeMillis() + ".jpg");
                        cv.put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
                        camUri = getContentResolver().insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv);
                        Intent cam = new Intent(android.provider.MediaStore.ACTION_IMAGE_CAPTURE);
                        cam.putExtra(android.provider.MediaStore.EXTRA_OUTPUT, camUri);
                        cam.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivityForResult(cam, REQ_FILE);
                        return true;
                    }
                    startActivityForResult(params.createIntent(), REQ_FILE);
                } catch (Exception e) {
                    fileCb = null; cb.onReceiveValue(null);
                }
                return true;
            }

            @Override
            public void onPermissionRequest(PermissionRequest req) {   // microfono solo per l'indirizzo configurato
                if (origin.equals(originOf(req.getOrigin())) && isAudioOnly(req.getResources()))
                    req.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});   // solo microfono, mai camera/altro
                else req.deny();
            }
        });
        setContentView(framed(web));
        web.loadUrl(pendingVoice ? url + "?voce=1" : url);
        pendingVoice = false;
    }

    private ValueCallback<Uri[]> fileCb;
    private Uri camUri;
    private Uri dlUri;
    private java.io.OutputStream dlOut;
    private String dlName = "";
    private static final int REQ_FILE = 7301;

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == REQ_FILE && fileCb != null) {
            Uri[] out = null;
            if (camUri != null) {   // foto appena scattata
                if (res == RESULT_OK) out = new Uri[]{camUri};
                else try { getContentResolver().delete(camUri, null, null); } catch (Exception e) { /* voce vuota: pazienza */ }
                camUri = null;
            } else if (res == RESULT_OK) out = WebChromeClient.FileChooserParams.parseResult(res, data);
            fileCb.onReceiveValue(out);
            fileCb = null;
            return;
        }
        super.onActivityResult(req, res, data);
    }

    /** Origine completa: schema + host + porta (443 se assente). Mai solo il nome host. */
    static String originOf(Uri u) {
        if (u == null || u.getScheme() == null || u.getHost() == null) return "";
        int port = u.getPort() == -1 ? ("https".equals(u.getScheme()) ? 443 : 80) : u.getPort();
        return u.getScheme().toLowerCase(Locale.ROOT) + "://" + u.getHost().toLowerCase(Locale.ROOT) + ":" + port;
    }

    private static boolean isAudioOnly(String[] res) {
        if (res == null || res.length == 0) return false;
        for (String r : res) if (!PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) return false;
        return true;
    }

    /** Il ponte risponde solo se la pagina corrente ha la nostra origine. */
    private volatile String seenUrl = "";   // ultimo indirizzo visto sul thread dell'interfaccia (i metodi del ponte girano su un altro thread)

    private boolean trusted() {
        if (web == null) return false;
        // WebView.getUrl() si può chiamare solo dal thread dell'interfaccia: il ponte (JavaBridge) usa l'ultimo indirizzo visto
        String u = android.os.Looper.myLooper() == android.os.Looper.getMainLooper() ? String.valueOf(web.getUrl()) : seenUrl;
        return origin.equals(originOf(Uri.parse(u)));
    }

    /** true = gestita qui. Solo la stessa origine nella WebView; tel/sms/geo → app di sistema; https esterni → browser; il resto bloccato. */
    private boolean route(Uri u) {
        String sc = u.getScheme() == null ? "" : u.getScheme();
        try {
            switch (sc) {
                case "https": case "http":   // gli indirizzi nelle risposte (aperti dopo un Sì) vanno al browser
                    if (origin.equals(originOf(u))) return false;
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                    return true;
                case "tel":
                    startActivity(new Intent(Intent.ACTION_DIAL, u));   // compone il numero, NON chiama: tocca l'utente
                    return true;
                case "sms": case "smsto": case "geo":
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                    return true;
                default:
                    return true;
            }
        } catch (Exception ex) {
            Toast.makeText(this, tr("Nessuna app per aprirlo", "No app can open this"), Toast.LENGTH_SHORT).show();
            return true;
        }
    }

    /**
     * Ponte pagina ↔ app SENZA addJavascriptInterface (che sarebbe visibile a ogni frame): a pagina caricata l'app consegna una
     * MessagePort con postWebMessage, solo al frame principale e solo se l'origine è la nostra. Gli iframe non la ricevono.
     * Pagina → app: JSON {a: listen|stop|say|hush|sb|sc|se, ...}; le risposte dei salvataggi tornano sulla stessa porta come {id, ok}, quelle della voce come {say, e}.
     */
    private android.webkit.WebMessagePort nativePort;
    private final java.util.concurrent.ExecutorService io = java.util.concurrent.Executors.newSingleThreadExecutor();

    /** tetto sul totale dei byte di UN file salvato dal ponte (server: file singolo ≤500 MB, ZIP ≤200 MB). */
    private static final long MAX_DOWNLOAD = 600L * 1024 * 1024;
    private long dlBytes = 0;

    private void offerPort(String url) {
        if (web == null || !origin.equals(originOf(Uri.parse(String.valueOf(url))))) return;
        try {
            if (nativePort != null) { try { nativePort.close(); } catch (Exception e) { /* già chiusa */ } }
            android.webkit.WebMessagePort[] ch = web.createWebMessageChannel();
            nativePort = ch[0];
            ch[0].setWebMessageCallback(new android.webkit.WebMessagePort.WebMessageCallback() {
                @Override
                public void onMessage(android.webkit.WebMessagePort p, android.webkit.WebMessage m) { onPortMessage(m.getData()); }
            });
            web.postWebMessage(new android.webkit.WebMessage("vabs-port", new android.webkit.WebMessagePort[]{ch[1]}), Uri.parse(origin));
            hush();   // pagina nuova: la voce di prima tace
            post("{\"tts\":true}");
        } catch (Exception e) {
            dbg = "ponte: " + e;
        }
    }

    private void onPortMessage(String data) {
        if (data == null || data.length() > 3_000_000 || !trusted()) { android.util.Log.w("VabsBridge", "messaggio scartato (len=" + (data == null ? -1 : data.length()) + ", trusted=" + trusted() + ")"); return; }
        try {
            final JSONObject o = new JSONObject(data);
            final String a = o.optString("a");
            switch (a) {
                case "listen": startListening(o.optString("l", "")); break;
                case "stop": if (rec != null) rec.stopListening(); break;
                case "say": say(o.optInt("i", 0), o.optString("t", ""), java.util.Locale.forLanguageTag(o.optString("l", "")), 0, ++ttsTurn); break;
                case "hush": hush(); break;
                case "sb": case "sc": case "se":
                    final int id = o.optInt("id", 0);
                    io.execute(() -> {
                        boolean ok = a.equals("sb") ? saveBegin(o.optString("n", null), o.optString("m", ""))
                                : a.equals("sc") ? saveChunk(o.optString("d", null)) : saveEnd(o.optBoolean("ok", false));
                        reply(id, ok);
                    });
                    break;
                default: break;
            }
        } catch (Exception e) { android.util.Log.w("VabsBridge", "messaggio non valido: " + e); }
    }

    private void reply(int id, boolean ok) { post("{\"id\":" + id + ",\"ok\":" + ok + "}"); }

    private void post(String json) {
        runOnUiThread(() -> {
            try { if (nativePort != null) nativePort.postMessage(new android.webkit.WebMessage(json)); }
            catch (Exception e) { /* porta chiusa */ }
        });
    }

    /** Voce del telefono, per le lingue che il PC non sa leggere (la WebView non ha speechSynthesis). SOLO voci installate: una voce di rete manderebbe il testo fuori. */
    private static final String[] TTS_ENGINES = {null, "com.google.android.tts"};   // quello scelto dall'utente, poi Google (più lingue)
    private android.speech.tts.TextToSpeech tts;
    private boolean ttsReady;
    private int ttsTurn;   // cresce a ogni frase e a ogni stop: ciò che arriva in ritardo non parla
    private android.media.AudioFocusRequest ttsFocus;

    private void say(int id, String text, java.util.Locale loc, int engine, int turn) {
        if (turn != ttsTurn) return;
        if (ttsReady && installedVoice(loc)) { speakNow(id, text, turn); return; }
        if (engine >= TTS_ENGINES.length) { said(id, "error"); return; }
        closeTts();
        tts = new android.speech.tts.TextToSpeech(this, st -> new android.os.Handler(getMainLooper()).post(() -> {
            if (turn != ttsTurn || tts == null) return;
            ttsReady = st == android.speech.tts.TextToSpeech.SUCCESS;
            say(id, text, loc, engine + 1, turn);
        }), TTS_ENGINES[engine]);
    }

    private boolean installedVoice(java.util.Locale loc) {
        try {
            if (tts.setLanguage(loc) < android.speech.tts.TextToSpeech.LANG_AVAILABLE) return false;
            if (onPhone(tts.getVoice())) return true;
            for (android.speech.tts.Voice v : tts.getVoices())
                if (onPhone(v) && v.getLocale().getISO3Language().equals(loc.getISO3Language())) return tts.setVoice(v) == android.speech.tts.TextToSpeech.SUCCESS;
            android.util.Log.i("VabsVoice", tts.getDefaultEngine() + ": nessuna voce installata per " + loc);
        } catch (Exception e) { android.util.Log.w("VabsVoice", "voci non leggibili: " + e); }
        return false;
    }

    private static boolean onPhone(android.speech.tts.Voice v) {
        return v != null && !v.isNetworkConnectionRequired() && !v.getFeatures().contains(android.speech.tts.TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED);
    }

    private void speakNow(int id, String text, int turn) {
        android.media.AudioManager am = (android.media.AudioManager) getSystemService(AUDIO_SERVICE);
        freeFocus();
        ttsFocus = new android.media.AudioFocusRequest.Builder(android.media.AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            .setOnAudioFocusChangeListener(c -> { if (c < 0 && turn == ttsTurn) { hush(); said(id, "stop"); } }).build();   // telefonata o altra app: si ferma
        if (am.requestAudioFocus(ttsFocus) != android.media.AudioManager.AUDIOFOCUS_REQUEST_GRANTED) { ttsFocus = null; said(id, "stop"); return; }   // telefonata già in corso
        tts.setOnUtteranceProgressListener(new android.speech.tts.UtteranceProgressListener() {
            @Override public void onStart(String u) { said(id, "start"); }
            @Override public void onDone(String u) { android.util.Log.i("VabsVoice", "finito"); over("end"); }
            @Override public void onError(String u) { over("error"); }
            private void over(String e) { runOnUiThread(() -> { if (turn == ttsTurn) { freeFocus(); said(id, e); } }); }
        });
        android.util.Log.i("VabsVoice", "legge " + (tts.getVoice() == null ? "?" : tts.getVoice().getName()));   // mai il testo
        if (tts.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "v" + id) != android.speech.tts.TextToSpeech.SUCCESS) { freeFocus(); said(id, "error"); }
    }

    private void said(int id, String e) { post("{\"say\":" + id + ",\"e\":\"" + e + "\"}"); }

    private void freeFocus() {
        if (ttsFocus != null) ((android.media.AudioManager) getSystemService(AUDIO_SERVICE)).abandonAudioFocusRequest(ttsFocus);
        ttsFocus = null;
    }

    private void hush() {
        ttsTurn++;
        if (tts != null && ttsReady) tts.stop();
        freeFocus();
    }

    private void closeTts() {
        if (tts != null) { try { tts.shutdown(); } catch (Exception e) { /* motore già chiuso */ } }
        tts = null; ttsReady = false;
    }

    /** file scaricato dal PC → cartella Download del telefono, a pezzi (MediaStore: nessun permesso). Solo dalla nostra origine. */
    private synchronized boolean saveBegin(String name, String mime) {
        if (!trusted() || name == null) return false;
        try {
            saveEnd(false);   // un salvataggio per volta: l'eventuale precedente incompleto si toglie
            String safe = name.replace("\\", "/");
            safe = safe.substring(safe.lastIndexOf('/') + 1).replaceAll("[^\\w.\\- ()]", "_");
            if (safe.isEmpty() || safe.startsWith(".")) safe = "vabs-" + safe;
            android.content.ContentValues cv = new android.content.ContentValues();
            cv.put(android.provider.MediaStore.Downloads.DISPLAY_NAME, safe);
            cv.put(android.provider.MediaStore.Downloads.MIME_TYPE, mime == null || mime.isEmpty() ? "application/octet-stream" : mime);
            cv.put(android.provider.MediaStore.Downloads.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS);
            dlUri = getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
            if (dlUri == null) return false;
            dlName = safe;
            dlOut = getContentResolver().openOutputStream(dlUri);
            if (dlOut == null) { saveEnd(false); return false; }
            return true;
        } catch (Exception e) {
            saveEnd(false);   // niente voce vuota rimasta in Download
            return false;
        }
    }

    private synchronized boolean saveChunk(String b64) {
        if (!trusted() || dlOut == null || b64 == null) return false;
        try {
            byte[] raw = android.util.Base64.decode(b64, android.util.Base64.DEFAULT);
            if (dlBytes + raw.length > MAX_DOWNLOAD) {   // oltre il tetto: annulla pulito, voce parziale tolta
                android.util.Log.w("VabsBridge", "download oltre il tetto (" + MAX_DOWNLOAD + " byte): annullato");
                saveEnd(false);
                return false;
            }
            dlOut.write(raw);
            dlBytes += raw.length;
            return true;
        } catch (Exception e) {
            saveEnd(false);   // errore di scrittura: niente file a metà
            return false;
        }
    }

    private synchronized boolean saveEnd(boolean ok) {
        if (dlUri == null) return false;
        if (!trusted()) ok = false;   // pagina non fidata: niente file salvato, voce parziale tolta
        boolean done = false;
        try {
            if (dlOut != null) dlOut.close();
            done = ok;
        } catch (Exception e) { /* chiusura fallita */ }
        if (!done) { try { getContentResolver().delete(dlUri, null, null); } catch (Exception e) { /* voce parziale */ } }
        else { final String shown = dlName; runOnUiThread(() -> Toast.makeText(MainActivity.this, tr("Salvato in Download: ", "Saved to Downloads: ") + shown, Toast.LENGTH_LONG).show()); }
        dlOut = null; dlUri = null; dlBytes = 0;
        return done;
    }

    private synchronized void discardDownload() {
        if (dlUri == null) return;
        try { if (dlOut != null) dlOut.close(); } catch (Exception e) { /* chiusura fallita */ }
        try { getContentResolver().delete(dlUri, null, null); } catch (Exception e) { /* voce parziale */ }
        dlOut = null; dlUri = null; dlBytes = 0;
    }

    private void js(String call) {
        if (web != null) web.post(() -> web.evaluateJavascript("window.vabsNative&&window.vabsNative." + call, null));
    }

    private void startListening(String lang) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            js("onerror('not-allowed')"); js("onend()");
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { js("onerror('service-not-allowed')"); js("onend()"); return; }
        // un riconoscitore solo, che si riusa. Distruggerlo e rifarlo a ogni ascolto scollegava anche quello nuovo: errore 11 (ERROR_SERVER_DISCONNECTED)
        if (rec != null) rec.cancel(); else rec = newRecognizer();
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM).putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang == null || lang.isEmpty() ? Locale.getDefault().toLanguageTag() : lang)
                // il riconoscitore di sistema chiude troppo presto (rumore = «inizio parlato», poi silenzio = niente): più pazienza e riconoscimento in rete
                .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, false)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3)
                .putExtra("android.speech.extras.SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS", 2200L)
                .putExtra("android.speech.extras.SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS", 1800L)
                .putExtra("android.speech.extras.SPEECH_INPUT_MINIMUM_LENGTH_MILLIS", 4000L);
        rec.startListening(i);
    }

    private SpeechRecognizer newRecognizer() {
        SpeechRecognizer r = SpeechRecognizer.createSpeechRecognizer(this);
        r.setRecognitionListener(new RecognitionListener() {
            public void onReadyForSpeech(Bundle p) {}
            public void onBeginningOfSpeech() {}
            public void onRmsChanged(float v) {}
            public void onBufferReceived(byte[] b) {}
            public void onEndOfSpeech() {}
            public void onEvent(int t, Bundle p) {}
            public void onPartialResults(Bundle p) { pass(p); }
            public void onResults(Bundle p) { pass(p); js("onend()"); }
            public void onError(int code) {
                js("onerror(" + JSONObject.quote(code == SpeechRecognizer.ERROR_NO_MATCH || code == SpeechRecognizer.ERROR_SPEECH_TIMEOUT
                        ? "no-speech" : "error-" + code) + ")");
                js("onend()");
                if (code == 11 && rec == r) { rec = null; r.destroy(); }   // scollegato: questo non serve più, il prossimo ascolto ne crea uno
            }
            private void pass(Bundle p) {
                ArrayList<String> t = p.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                if (t != null && !t.isEmpty()) js("onresult(" + JSONObject.quote(t.get(0)) + ")");
            }
        });
        return r;
    }

    @Override
    public void onBackPressed() {   // prima la pagina chiude il pannello aperto; se non c'è, o non risponde entro 700 ms, si esce
        if (web == null || !web.isAttachedToWindow()) { super.onBackPressed(); return; }
        final boolean[] done = {false};
        final Runnable leave = () -> {
            if (done[0]) return;
            done[0] = true;
            if (web != null && web.canGoBack()) web.goBack(); else MainActivity.super.onBackPressed();
        };
        web.postDelayed(leave, 700);
        web.evaluateJavascript("!!(window.vabsBack&&window.vabsBack())", r -> { if ("true".equals(r)) done[0] = true; else leave.run(); });
    }

    @Override
    protected void onPause() {   // salva subito i cookie (sessione) su disco, cosi non si perdono chiudendo l app
        CookieManager.getInstance().flush();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        unregisterReceiver(screenOff);
        hush(); closeTts();
        if (rec != null) { try { rec.destroy(); } catch (Exception e) { /* già distrutto */ } rec = null; }
        if (nativePort != null) {
            try { nativePort.setWebMessageCallback(null); nativePort.close(); } catch (Exception e) { /* già chiusa */ }
            nativePort = null;
        }
        io.shutdownNow();   // niente nuovi pezzi dopo la chiusura
        discardDownload();  // download a metà: chiude il flusso e toglie la voce MediaStore parziale
        if (web != null) {
            try {
                web.stopLoading();
                web.setWebViewClient(new WebViewClient());
                web.setWebChromeClient(null);
                ViewGroup parent = (ViewGroup) web.getParent();
                if (parent != null) parent.removeView(web);
                web.removeAllViews();
                web.destroy();
            } catch (Exception e) { /* WebView già staccata */ }
            web = null;
        }
        super.onDestroy();
    }
}
