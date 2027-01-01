package com.tolino.einkdisplay;

import android.app.Activity;
import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.RelativeLayout;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Calendar;
import java.util.Locale;
import java.util.TimeZone;

public class MainActivity extends Activity {
    public static final String WEATHER_URL = "__HA_BASE_URL__/local/tolino_weather.png";
    public static final String CLIMATE_URL = "__HA_BASE_URL__/local/tolino_climate.png";
    public static final String ENERGY_URL = "__HA_BASE_URL__/local/tolino_energy.png";
    public static final String HEATING_URL = "__HA_BASE_URL__/local/tolino_heating.png";
    public static final String NETWORK_URL = "__HA_BASE_URL__/local/tolino_network.png";
    public static final String CALENDAR_URL = "__HA_BASE_URL__/local/tolino_calendar.png";
    public static final String WEBHOOK_URL = "__HA_BASE_URL__/api/webhook/tolino_vision_2_status";
    public static final String ACTION_REFRESH = "com.tolino.einkdisplay.ACTION_REFRESH";

    // Current view index (30-min cycle, 5 min each):
    // 0=weather (:00/:30), 1=climate (:05/:35), 2=energy (:10/:40),
    // 3=heating (:15/:45), 4=network (:20/:50), 5=calendar (:25/:55)
    private volatile int currentView = 0;
    private volatile int tapCount = 0;

    private static final String[] WEEKDAYS_DE = {
        "", "Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"
    };
    private static final String[] MONTHS_DE = {
        "Januar", "Februar", "März", "April", "Mai", "Juni",
        "Juli", "August", "September", "Oktober", "November", "Dezember"
    };

    private TextView dateView;
    private BatteryIconView batteryView;
    private TextView timeView;
    private ImageView imageView;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private volatile boolean isFetching = false;

    private final BroadcastReceiver timeTickReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            updateClock();
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().addFlags(
            WindowManager.LayoutParams.FLAG_FULLSCREEN
            | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
            | WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED
            | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON
            | WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD
        );

        // Root vertical layout: 72px native header (date + live clock + divider) + 952px weather PNG
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.WHITE);
        root.setLayoutParams(new ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT
        ));

        // Header row (84px + 4px black divider = 88px)
        RelativeLayout header = new RelativeLayout(this);
        header.setBackgroundColor(Color.WHITE);
        header.setPadding(30, 0, 30, 0);
        header.setLayoutParams(new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 84
        ));

        dateView = new TextView(this);
        dateView.setTextColor(Color.BLACK);
        dateView.setTypeface(Typeface.SANS_SERIF, Typeface.BOLD);
        dateView.setTextSize(TypedValue.COMPLEX_UNIT_PX, 36);
        dateView.setGravity(Gravity.CENTER_VERTICAL);
        RelativeLayout.LayoutParams dateLp = new RelativeLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.MATCH_PARENT
        );
        dateLp.addRule(RelativeLayout.ALIGN_PARENT_LEFT);
        header.addView(dateView, dateLp);

        timeView = new TextView(this);
        timeView.setId(1002);
        timeView.setTextColor(Color.BLACK);
        timeView.setTypeface(Typeface.SANS_SERIF, Typeface.BOLD);
        timeView.setTextSize(TypedValue.COMPLEX_UNIT_PX, 46);
        timeView.setGravity(Gravity.CENTER_VERTICAL);
        RelativeLayout.LayoutParams timeLp = new RelativeLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.MATCH_PARENT
        );
        timeLp.addRule(RelativeLayout.ALIGN_PARENT_RIGHT);
        header.addView(timeView, timeLp);

        batteryView = new BatteryIconView(this);
        RelativeLayout.LayoutParams batLp = new RelativeLayout.LayoutParams(82, 30);
        batLp.addRule(RelativeLayout.LEFT_OF, 1002);
        batLp.addRule(RelativeLayout.CENTER_VERTICAL);
        batLp.setMargins(0, 0, 18, 0);
        header.addView(batteryView, batLp);

        root.addView(header);

        // 4px crisp black divider line (matching renderer padding=30px)
        View divider = new View(this);
        divider.setBackgroundColor(Color.BLACK);
        LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 4
        );
        divLp.setMargins(30, 0, 30, 0);
        root.addView(divider, divLp);

        // Weather PNG body (758x952)
        imageView = new ImageView(this);
        imageView.setBackgroundColor(Color.WHITE);
        imageView.setScaleType(ImageView.ScaleType.FIT_XY);
        LinearLayout.LayoutParams imgLp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1.0f
        );
        imageView.setLayoutParams(imgLp);
        imageView.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                updateClock();
                tapCount++;
                getSharedPreferences("tolino_prefs", MODE_PRIVATE)
                    .edit().putInt("tap_count", tapCount).apply();
                // Tap rotates immediately across all 6 views
                currentView = (currentView + 1) % 6;
                fetchAndDisplay(currentView);
            }
        });
        root.addView(imageView);

        setContentView(root);

        tapCount = getSharedPreferences("tolino_prefs", MODE_PRIVATE).getInt("tap_count", 0);
        applyImmersiveMode();
        updateClock();
        currentView = getViewSlotNow();
        loadCachedBitmap(currentView);
        scheduleNextRefresh(this);
        fetchAndDisplay(currentView);
    }

    @Override
    protected void onResume() {
        super.onResume();
        IntentFilter filter = new IntentFilter();
        filter.addAction(Intent.ACTION_TIME_TICK);
        filter.addAction(Intent.ACTION_TIME_CHANGED);
        filter.addAction(Intent.ACTION_DATE_CHANGED);
        registerReceiver(timeTickReceiver, filter);
        updateClock();
        applyImmersiveMode();
    }

    @Override
    protected void onPause() {
        super.onPause();
        try {
            unregisterReceiver(timeTickReceiver);
        } catch (Exception ignored) {
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        applyImmersiveMode();
        updateClock();
        currentView = getViewSlotNow();
        scheduleNextRefresh(this);
        fetchAndDisplay(currentView);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            applyImmersiveMode();
        }
    }

    private void updateClock() {
        Calendar cal = Calendar.getInstance(TimeZone.getTimeZone("Europe/Berlin"), Locale.GERMANY);
        String wd = WEEKDAYS_DE[cal.get(Calendar.DAY_OF_WEEK)];
        int day = cal.get(Calendar.DAY_OF_MONTH);
        String month = MONTHS_DE[cal.get(Calendar.MONTH)];
        int hour = cal.get(Calendar.HOUR_OF_DAY);
        int min = cal.get(Calendar.MINUTE);

        dateView.setText(wd + ", " + day + ". " + month);
        timeView.setText(String.format(Locale.US, "%02d:%02d", hour, min));

        try {
            Intent bi = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (bi != null) {
                int level = bi.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = bi.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                int status = bi.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                if (level >= 0 && scale > 0) {
                    int pct = (level * 100) / scale;
                    boolean chg = (status == BatteryManager.BATTERY_STATUS_CHARGING);
                    batteryView.setBattery(pct, chg);
                }
            }
        } catch (Exception ignored) {
        }
    }

    private void applyImmersiveMode() {
        if (Build.VERSION.SDK_INT >= 19) {
            getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
            );
        }
    }

    public static int getViewSlotNow() {
        Calendar cal = Calendar.getInstance(TimeZone.getTimeZone("Europe/Berlin"), Locale.GERMANY);
        // Clean 30-min cycle (5 min per view): 0=Weather, 1=Climate, 2=Energy, 3=Heating, 4=Network, 5=Calendar
        return (cal.get(Calendar.MINUTE) % 30) / 5;
    }

    public static void scheduleNextRefresh(Context ctx) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        Intent i = new Intent(ctx, WakeReceiver.class);
        i.setAction(ACTION_REFRESH);
        PendingIntent pi = PendingIntent.getBroadcast(
            ctx, 0, i, PendingIntent.FLAG_UPDATE_CURRENT
        );
        // Align strictly to every 5-minute mark + 8s (:00:08, :05:08, :10:08, :15:08, ...)
        long nowMs = System.currentTimeMillis();
        Calendar cal = Calendar.getInstance(TimeZone.getTimeZone("Europe/Berlin"), Locale.GERMANY);
        cal.setTimeInMillis(nowMs);
        int secInFive = (cal.get(Calendar.MINUTE) % 5) * 60 + cal.get(Calendar.SECOND);
        long delaySec = (secInFive < 8) ? (8 - secInFive) : ((300 - secInFive) + 8);
        long triggerAt = nowMs + Math.max(15L, delaySec) * 1000L;
        if (Build.VERSION.SDK_INT >= 19) {
            am.setExact(AlarmManager.RTC_WAKEUP, triggerAt, pi);
        } else {
            am.set(AlarmManager.RTC_WAKEUP, triggerAt, pi);
        }
    }

    private File getCacheFile(int viewIdx) {
        String name = (viewIdx == 0) ? "weather_cache.png"
                : (viewIdx == 1) ? "climate_cache.png"
                : (viewIdx == 2) ? "energy_cache.png"
                : (viewIdx == 3) ? "heating_cache.png"
                : (viewIdx == 4) ? "network_cache.png" : "calendar_cache.png";
        return new File(getFilesDir(), name);
    }

    private String getUrlForView(int viewIdx) {
        if (viewIdx == 1) return CLIMATE_URL;
        if (viewIdx == 2) return ENERGY_URL;
        if (viewIdx == 3) return HEATING_URL;
        if (viewIdx == 4) return NETWORK_URL;
        if (viewIdx == 5) return CALENDAR_URL;
        return WEATHER_URL;
    }

    private void loadCachedBitmap(int viewIdx) {
        File f = getCacheFile(viewIdx);
        if (f.exists()) {
            Bitmap bmp = BitmapFactory.decodeFile(f.getAbsolutePath());
            if (bmp != null) {
                imageView.setImageBitmap(bmp);
            }
        }
    }

    private void fetchAndDisplay(final int viewIdx) {
        if (isFetching) return;
        isFetching = true;

        new Thread(new Runnable() {
            @Override
            public void run() {
                PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
                PowerManager.WakeLock cpuLock = null;
                WifiManager.WifiLock wifiLock = null;
                try {
                    if (pm != null) {
                        cpuLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "TolinoWeather:Fetch");
                        cpuLock.acquire(30000L);
                    }
                    WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                    if (wm != null) {
                        if (!wm.isWifiEnabled()) {
                            wm.setWifiEnabled(true);
                        }
                        wifiLock = wm.createWifiLock(WifiManager.WIFI_MODE_FULL, "TolinoWeather:Wifi");
                        wifiLock.acquire();
                    }

                    // 1. Report battery & charge-limit status to Home Assistant webhook
                    postBatteryStatus();

                    // 2. Fetch active view PNG locally from Home Assistant
                    String targetUrl = getUrlForView(viewIdx) + "?t=" + System.currentTimeMillis();
                    byte[] data = downloadWithRetries(targetUrl, 4);
                    if (data != null && data.length > 1000) {
                        final Bitmap bmp = BitmapFactory.decodeByteArray(data, 0, data.length);
                        if (bmp != null) {
                            writeFileQuietly(getCacheFile(viewIdx), data);
                            handler.post(new Runnable() {
                                @Override
                                public void run() {
                                    updateClock();
                                    // Brief black flash only in content area to clear E-Ink ghosting
                                    imageView.setImageDrawable(null);
                                    imageView.setBackgroundColor(Color.BLACK);
                                    handler.postDelayed(new Runnable() {
                                        @Override
                                        public void run() {
                                            imageView.setBackgroundColor(Color.WHITE);
                                            imageView.setImageBitmap(bmp);
                                            applyImmersiveMode();
                                        }
                                    }, 220);
                                }
                            });
                        }
                    }
                } finally {
                    if (wifiLock != null && wifiLock.isHeld()) {
                        try { wifiLock.release(); } catch (Exception ignored) {}
                    }
                    if (cpuLock != null && cpuLock.isHeld()) {
                        try { cpuLock.release(); } catch (Exception ignored) {}
                    }
                    WakeReceiver.releaseWakeLock();
                    isFetching = false;
                }
            }
        }).start();
    }

    private void postBatteryStatus() {
        HttpURLConnection conn = null;
        try {
            Intent bi = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            int pct = -1;
            boolean charging = false;
            if (bi != null) {
                int level = bi.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = bi.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                int status = bi.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                if (level >= 0 && scale > 0) pct = (level * 100) / scale;
                charging = (status == BatteryManager.BATTERY_STATUS_CHARGING
                        || status == BatteryManager.BATTERY_STATUS_FULL);
            }
            String chgctl = readLineQuietly("/sys/bus/i2c/devices/2-0032/chgctl1", "unknown");
            String json = "{\"battery\":" + pct + ",\"charging\":" + (charging ? "true" : "false")
                    + ",\"chgctl1\":\"" + chgctl + "\",\"taps\":" + tapCount + "}";

            URL url = new URL(WEBHOOK_URL);
            conn = (HttpURLConnection) url.openConnection();
            conn.setConnectTimeout(5000);
            conn.setReadTimeout(5000);
            conn.setRequestMethod("POST");
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json");
            byte[] payload = json.getBytes("UTF-8");
            conn.setFixedLengthStreamingMode(payload.length);
            OutputStream os = conn.getOutputStream();
            os.write(payload);
            os.flush();
            os.close();
            conn.getResponseCode();
        } catch (Exception ignored) {
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private String readLineQuietly(String path, String fallback) {
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader(path));
            String line = br.readLine();
            return (line != null) ? line.trim() : fallback;
        } catch (Exception ignored) {
            return fallback;
        } finally {
            if (br != null) {
                try { br.close(); } catch (Exception ignored) {}
            }
        }
    }

    private byte[] downloadWithRetries(String urlStr, int attempts) {
        for (int attempt = 0; attempt < attempts; attempt++) {
            HttpURLConnection conn = null;
            try {
                URL url = new URL(urlStr);
                conn = (HttpURLConnection) url.openConnection();
                conn.setConnectTimeout(6000);
                conn.setReadTimeout(8000);
                conn.setUseCaches(false);
                conn.setRequestMethod("GET");
                if (conn.getResponseCode() == 200) {
                    InputStream is = conn.getInputStream();
                    ByteArrayOutputStream bos = new ByteArrayOutputStream();
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = is.read(buf)) != -1) {
                        bos.write(buf, 0, n);
                    }
                    is.close();
                    return bos.toByteArray();
                }
            } catch (Exception ignored) {
            } finally {
                if (conn != null) conn.disconnect();
            }
            try { Thread.sleep(3000); } catch (InterruptedException ignored) {}
        }
        return null;
    }

    private void writeFileQuietly(File file, byte[] data) {
        try {
            File parent = file.getParentFile();
            if (parent != null && !parent.exists()) {
                parent.mkdirs();
            }
            FileOutputStream fos = new FileOutputStream(file);
            fos.write(data);
            fos.flush();
            fos.close();
        } catch (Exception ignored) {
        }
    }

    private static class BatteryIconView extends View {
        private int percent = 0;
        private boolean charging = false;
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint levelPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        BatteryIconView(Context ctx) {
            super(ctx);
            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setColor(Color.BLACK);
            strokePaint.setStrokeWidth(2.6f);

            fillPaint.setStyle(Paint.Style.FILL);
            fillPaint.setColor(Color.BLACK);

            levelPaint.setStyle(Paint.Style.FILL);
            levelPaint.setColor(Color.rgb(212, 212, 212));

            textPaint.setColor(Color.BLACK);
            textPaint.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
            textPaint.setTextSize(16f);
            textPaint.setTextAlign(Paint.Align.CENTER);
        }

        void setBattery(int pct, boolean chg) {
            this.percent = Math.max(0, Math.min(100, pct));
            this.charging = chg;
            invalidate();
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float h = getHeight();
            float w = getWidth();

            // Optional crisp black lightning bolt on the left when charging
            float batLeft = 18f;
            if (charging) {
                Path bolt = new Path();
                bolt.moveTo(11f, 3f);
                bolt.lineTo(2f, 16f);
                bolt.lineTo(8.5f, 16f);
                bolt.lineTo(5.5f, 27f);
                bolt.lineTo(15f, 13.5f);
                bolt.lineTo(8.5f, 13.5f);
                bolt.close();
                canvas.drawPath(bolt, fillPaint);
            }

            // Battery body + right terminal nub
            float batTop = 3f;
            float batBottom = h - 3f;
            float batRight = w - 6f;
            RectF body = new RectF(batLeft, batTop, batRight, batBottom);

            // Light gray fill proportional to battery percentage (keeps black text crisp)
            float innerPad = 2.8f;
            float innerW = (batRight - batLeft) - 2f * innerPad;
            float fillW = innerW * (percent / 100f);
            if (fillW > 1f) {
                RectF lvl = new RectF(
                    batLeft + innerPad,
                    batTop + innerPad,
                    batLeft + innerPad + fillW,
                    batBottom - innerPad
                );
                canvas.drawRoundRect(lvl, 1.5f, 1.5f, levelPaint);
            }

            // Crisp black outer battery frame
            canvas.drawRoundRect(body, 4f, 4f, strokePaint);

            // Battery positive terminal nub
            float nubTop = h * 0.30f;
            float nubBottom = h * 0.70f;
            RectF nub = new RectF(batRight + 1f, nubTop, w - 1f, nubBottom);
            canvas.drawRoundRect(nub, 1.5f, 1.5f, fillPaint);

            // Bold black percentage centered inside battery
            String label = String.valueOf(percent);
            Paint.FontMetrics fm = textPaint.getFontMetrics();
            float cx = (batLeft + batRight) / 2f;
            float cy = (batTop + batBottom) / 2f - (fm.ascent + fm.descent) / 2f;
            canvas.drawText(label, cx, cy, textPaint);
        }
    }
}
