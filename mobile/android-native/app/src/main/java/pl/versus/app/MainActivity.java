package pl.versus.app;

import android.annotation.SuppressLint;
import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.text.InputType;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.ValueCallback;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.Space;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.ArrayList;

/**
 * Natywny wrapper APK dla interfejsu Versus.
 *
 * Aplikacja nie przechowuje tokenu sama: robi to strona w WebView (localStorage).
 * Warstwa natywna odpowiada za bezpieczną konfigurację WebView, wybór adresu
 * serwera, obsługę błędów sieci i otwieranie obcych linków w przeglądarce.
 */
public class MainActivity extends Activity {

    private static final String TAG = "Versus";
    private static final String PREFS = "versus";
    private static final String KEY_URL = "url";
    private static final String DEFAULT_URL = "https://dremauslab.pl/versus/";
    private static final int INK = Color.parseColor("#0b0f0e");
    private static final int PAPER = Color.parseColor("#e8f1ea");
    private static final int MINT = Color.parseColor("#7ef0c0");
    private static final int MUTED = Color.parseColor("#93a79a");
    private static final int PANEL = Color.parseColor("#131b18");

    private WebView web;
    private FrameLayout root;
    private LinearLayout errorView;
    private TextView errorText;
    private ProgressBar progress;
    private SharedPreferences prefs;
    private String currentUrl;
    private boolean mainError = false;
    private ValueCallback<Uri[]> filePathCallback;
    private static final int REQUEST_FILE = 1001;
    private static final int REQUEST_MIC = 1002;
    private SpeechRecognizer speechRecognizer;
    private TextView micButton;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        currentUrl = prefs.getString(KEY_URL, DEFAULT_URL);
        buildUi();
        load(currentUrl);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void buildUi() {
        root = new FrameLayout(this);
        root.setBackgroundColor(INK);

        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);

        // Pasek natywny: tylko marka i wejście do ustawień. Nie dubluje nawigacji strony.
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(INK);
        bar.setPadding(dp(16), 0, dp(6), 0);

        TextView brand = new TextView(this);
        brand.setText("Versus");
        brand.setTextColor(PAPER);
        brand.setTextSize(16);
        brand.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        brand.setLetterSpacing(0.01f);
        bar.addView(brand, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Space spacer = new Space(this);
        bar.addView(spacer, new LinearLayout.LayoutParams(0, 1, 1f));

        micButton = new TextView(this);
        micButton.setText("Mikrofon");
        micButton.setTextColor(MINT);
        micButton.setTextSize(13);
        micButton.setGravity(Gravity.CENTER);
        micButton.setPadding(dp(10), dp(10), dp(10), dp(10));
        micButton.setContentDescription("Wpisz tekst głosem");
        micButton.setOnClickListener(v -> startVoice());
        bar.addView(micButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView settings = new TextView(this);
        settings.setText("Ustawienia");
        settings.setTextColor(MINT);
        settings.setTextSize(13);
        settings.setGravity(Gravity.CENTER);
        settings.setPadding(dp(12), dp(10), dp(12), dp(10));
        settings.setContentDescription("Ustawienia serwera");
        settings.setOnClickListener(v -> showSettings());
        bar.addView(settings, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setProgressTintList(ColorStateList.valueOf(MINT));
        progress.setBackgroundColor(Color.TRANSPARENT);
        progress.setVisibility(View.GONE);

        web = new WebView(this);
        web.setBackgroundColor(INK);
        web.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
        web.setWebViewClient(new VersusWebViewClient());
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progress.setProgress(newProgress);
                progress.setVisibility(newProgress < 100 ? View.VISIBLE : View.GONE);
            }

            @Override
            public boolean onShowFileChooser(
                    WebView view,
                    ValueCallback<Uri[]> callback,
                    WebChromeClient.FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                Intent intent = params.createIntent();
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                try {
                    startActivityForResult(intent, REQUEST_FILE);
                    return true;
                } catch (Exception error) {
                    filePathCallback = null;
                    Toast.makeText(MainActivity.this, "Nie można otworzyć wyboru pliku.", Toast.LENGTH_SHORT).show();
                    return false;
                }
            }

            @Override
            public boolean onConsoleMessage(android.webkit.ConsoleMessage message) {
                if (message.messageLevel() == android.webkit.ConsoleMessage.MessageLevel.ERROR) {
                    Log.w(TAG, "console: " + message.message());
                }
                return true;
            }
        });

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setTextZoom(100);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            s.setSafeBrowsingEnabled(true);
        }
        s.setUserAgentString(s.getUserAgentString() + " Versus/0.5");

        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        CookieManager.getInstance().setAcceptCookie(true);
        boolean debuggable = (getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        if (debuggable) {
            WebView.setWebContentsDebuggingEnabled(true);
        }

        column.addView(bar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(48)));
        column.addView(progress, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(2)));
        column.addView(web, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        root.addView(column, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        buildErrorView();
        root.addView(errorView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
    }

    private void buildErrorView() {
        errorView = new LinearLayout(this);
        errorView.setOrientation(LinearLayout.VERTICAL);
        errorView.setGravity(Gravity.CENTER);
        errorView.setBackgroundColor(INK);
        errorView.setPadding(dp(32), dp(32), dp(32), dp(32));
        errorView.setVisibility(View.GONE);

        TextView mark = new TextView(this);
        mark.setText("V");
        mark.setTextColor(INK);
        mark.setTextSize(24);
        mark.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        mark.setGravity(Gravity.CENTER);
        android.graphics.drawable.GradientDrawable badge = new android.graphics.drawable.GradientDrawable();
        badge.setColor(MINT);
        badge.setCornerRadius(dp(14));
        mark.setBackground(badge);
        LinearLayout.LayoutParams markParams = new LinearLayout.LayoutParams(dp(52), dp(52));
        markParams.bottomMargin = dp(24);
        errorView.addView(mark, markParams);

        TextView title = new TextView(this);
        title.setText("Brak połączenia z serwerem");
        title.setTextColor(PAPER);
        title.setTextSize(24);
        title.setGravity(Gravity.CENTER);
        errorView.addView(title);

        errorText = new TextView(this);
        errorText.setTextColor(MUTED);
        errorText.setTextSize(14);
        errorText.setGravity(Gravity.CENTER);
        errorText.setPadding(0, dp(10), 0, dp(24));
        errorView.addView(errorText);

        Button retry = new Button(this);
        retry.setText("Spróbuj ponownie");
        retry.setAllCaps(false);
        retry.setTextColor(INK);
        retry.setBackgroundTintList(ColorStateList.valueOf(MINT));
        retry.setOnClickListener(v -> load(currentUrl));
        errorView.addView(retry, new LinearLayout.LayoutParams(dp(220), dp(48)));

        TextView settings = new TextView(this);
        settings.setText("Zmień adres serwera");
        settings.setTextColor(MINT);
        settings.setTextSize(14);
        settings.setGravity(Gravity.CENTER);
        settings.setPadding(dp(10), dp(18), dp(10), dp(10));
        settings.setOnClickListener(v -> showSettings());
        errorView.addView(settings);
    }

    private void load(String url) {
        mainError = false;
        errorView.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);
        progress.setVisibility(View.VISIBLE);
        progress.setProgress(0);
        web.loadUrl(url);
    }

    private void showError(String message) {
        mainError = true;
        errorText.setText(message);
        errorView.setVisibility(View.VISIBLE);
        web.setVisibility(View.INVISIBLE);
        progress.setVisibility(View.GONE);
    }

    private boolean isSameHost(Uri uri) {
        try {
            URI base = new URI(currentUrl);
            return uri.getHost() != null && uri.getHost().equalsIgnoreCase(base.getHost());
        } catch (URISyntaxException | NullPointerException e) {
            return false;
        }
    }

    private void openExternal(Uri uri) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (Exception e) {
            Toast.makeText(this, "Nie można otworzyć linku.", Toast.LENGTH_SHORT).show();
        }
    }

    private final class VersusWebViewClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            return handleUrl(request.getUrl());
        }

        @SuppressWarnings("deprecation")
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, String url) {
            return handleUrl(Uri.parse(url));
        }

        private boolean handleUrl(Uri uri) {
            String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase();
            if (isSameHost(uri)) return false;
            if (scheme.equals("http") || scheme.equals("https")
                    || scheme.equals("mailto") || scheme.equals("tel")) {
                openExternal(uri);
            }
            return true;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            progress.setVisibility(View.GONE);
            if (!mainError) {
                errorView.setVisibility(View.GONE);
                web.setVisibility(View.VISIBLE);
            }
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame()) {
                showError(error.getDescription() == null
                        ? "Serwer nie odpowiada."
                        : error.getDescription().toString());
            }
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
            if (request.isForMainFrame() && response.getStatusCode() >= 400) {
                showError("Serwer zwrócił HTTP " + response.getStatusCode() + ".");
            }
        }

        @Override
        public void onReceivedSslError(WebView view, SslErrorHandler handler, android.net.http.SslError error) {
            handler.cancel();
            showError("Certyfikat HTTPS jest nieprawidłowy. Połączenie przerwane.");
        }
    }

    private String normalizeUrl(String input) {
        String text = input == null ? "" : input.trim();
        if (text.isEmpty()) return null;
        if (!text.contains("://")) text = "https://" + text;
        try {
            URI uri = new URI(text);
            String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase();
            if (!scheme.equals("https") && !scheme.equals("http")) return null;
            if (uri.getHost() == null) return null;
            if (scheme.equals("http")) {
                String host = uri.getHost().toLowerCase();
                boolean local = host.equals("localhost") || host.equals("127.0.0.1") || host.equals("10.0.2.2");
                if (!local) return null;
            }
            String result = uri.toString();
            if (!result.endsWith("/")) result += "/";
            return result;
        } catch (URISyntaxException e) {
            return null;
        }
    }

    private void startVoice() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQUEST_MIC);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            Toast.makeText(this, "Rozpoznawanie mowy nie jest dostępne na tym urządzeniu.", Toast.LENGTH_LONG).show();
            return;
        }
        if (speechRecognizer == null) {
            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this);
            speechRecognizer.setRecognitionListener(new VoiceListener());
        }
        if (micButton != null && "Słucham…".contentEquals(micButton.getText())) {
            speechRecognizer.cancel();
            resetMic();
            return;
        }
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pl-PL");
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        try {
            speechRecognizer.cancel();
            speechRecognizer.startListening(intent);
            if (micButton != null) micButton.setText("Słucham…");
        } catch (Exception error) {
            Toast.makeText(this, "Nie można uruchomić mikrofonu.", Toast.LENGTH_SHORT).show();
            resetMic();
        }
    }

    private void resetMic() {
        if (micButton != null) micButton.setText("Mikrofon");
    }

    private void insertVoiceText(String text) {
        if (text == null || text.trim().isEmpty() || web == null) return;
        String script = "window.versusInsertText && window.versusInsertText(" + JSONObject.quote(text.trim()) + ");";
        web.evaluateJavascript(script, null);
    }

    private final class VoiceListener implements RecognitionListener {
        @Override
        public void onReadyForSpeech(Bundle params) {
            if (micButton != null) micButton.setText("Słucham…");
        }

        @Override
        public void onBeginningOfSpeech() {}

        @Override
        public void onRmsChanged(float rmsdB) {}

        @Override
        public void onBufferReceived(byte[] buffer) {}

        @Override
        public void onEndOfSpeech() {}

        @Override
        public void onError(int error) {
            resetMic();
            String message = switch (error) {
                case SpeechRecognizer.ERROR_NO_MATCH -> "Nie rozpoznano mowy.";
                case SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "Brak mowy. Spróbuj ponownie.";
                case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Brak uprawnienia do mikrofonu.";
                case SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT ->
                        "Usługa rozpoznawania mowy jest niedostępna.";
                default -> "Nie udało się rozpoznać mowy.";
            };
            Toast.makeText(MainActivity.this, message, Toast.LENGTH_SHORT).show();
        }

        @Override
        public void onResults(Bundle results) {
            resetMic();
            ArrayList<String> texts = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (texts != null && !texts.isEmpty()) {
                insertVoiceText(texts.get(0));
            }
        }

        @Override
        public void onPartialResults(Bundle partialResults) {}

        @Override
        public void onEvent(int eventType, Bundle params) {}
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode == REQUEST_MIC) {
            if (grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                startVoice();
            } else {
                Toast.makeText(this, "Bez mikrofonu nie wpiszesz tekstu głosem.", Toast.LENGTH_LONG).show();
            }
            return;
        }
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
    }

    private void showSettings() {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(currentUrl);
        input.setSelectAllOnFocus(true);
        input.setTextColor(PAPER);
        input.setHintTextColor(MUTED);
        input.setHint("https://dremauslab.pl/versus/");
        int pad = dp(20);
        FrameLayout holder = new FrameLayout(this);
        holder.setPadding(pad, dp(8), pad, 0);
        holder.addView(input, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        new AlertDialog.Builder(this)
                .setTitle("Adres serwera")
                .setMessage("Podaj publiczny adres HTTPS albo lokalny adres testowy (localhost / 10.0.2.2).")
                .setView(holder)
                .setPositiveButton("Zapisz", (dialog, which) -> {
                    String url = normalizeUrl(input.getText().toString());
                    if (url == null) {
                        Toast.makeText(this, "Adres musi być HTTPS (HTTP tylko lokalnie).", Toast.LENGTH_LONG).show();
                        return;
                    }
                    currentUrl = url;
                    prefs.edit().putString(KEY_URL, url).apply();
                    load(url);
                })
                .setNeutralButton("Przywróć domyślny", (dialog, which) -> {
                    currentUrl = DEFAULT_URL;
                    prefs.edit().putString(KEY_URL, DEFAULT_URL).apply();
                    load(DEFAULT_URL);
                })
                .setNegativeButton("Anuluj", null)
                .show();
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override
    @SuppressWarnings("deprecation")
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQUEST_FILE) {
            if (filePathCallback != null) {
                Uri[] result = null;
                if (resultCode == RESULT_OK && data != null) {
                    android.content.ClipData clip = data.getClipData();
                    if (clip != null) {
                        result = new Uri[clip.getItemCount()];
                        for (int i = 0; i < clip.getItemCount(); i++) {
                            result[i] = clip.getItemAt(i).getUri();
                        }
                    } else if (data.getData() != null) {
                        result = new Uri[]{data.getData()};
                    }
                }
                filePathCallback.onReceiveValue(result);
                filePathCallback = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
    }

    @Override
    protected void onPause() {
        if (speechRecognizer != null) {
            speechRecognizer.cancel();
        }
        resetMic();
        if (web != null) web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (speechRecognizer != null) {
            speechRecognizer.destroy();
            speechRecognizer = null;
        }
        if (filePathCallback != null) {
            filePathCallback.onReceiveValue(null);
            filePathCallback = null;
        }
        if (web != null) {
            web.loadUrl("about:blank");
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
