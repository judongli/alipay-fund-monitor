package com.goz.fundbridge;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Bundle;
import android.os.IBinder;
import android.os.SystemClock;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;
import rikka.shizuku.Shizuku;

/** A visible activation screen; never enables ordinary accessibility or places orders. */
public final class StarterActivity extends Activity {
    TextView status;
    volatile boolean probing;
    boolean launched;
    final Shizuku.UserServiceArgs args = new Shizuku.UserServiceArgs(new ComponentName(Bridge.APP,UserService.class.getName()))
        .daemon(true).processNameSuffix("fund_automation").version(3);
    final Shizuku.OnBinderReceivedListener received=() -> runOnUiThread(this::check);
    final Shizuku.OnRequestPermissionResultListener granted=(code,result) -> runOnUiThread(() -> {
        if(result==PackageManager.PERMISSION_GRANTED) startBackend();else status.setText("尚未获得自动化授权。可再次点击启动，或在 Shizuku 中授权基金辅助。");
    });
    final ServiceConnection connection=new ServiceConnection() {
        public void onServiceConnected(ComponentName name,IBinder binder) {BridgeClient.connect(binder);poll(15000);}
        public void onServiceDisconnected(ComponentName name) {BridgeClient.connect(null);if(!launched)status.setText("自动化服务已停止，请重新启动。");}
    };
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(56,100,56,56);box.setBackgroundColor(Color.rgb(246,244,239));
        TextView title=new TextView(this);title.setText("基金辅助 · 自动化连接");title.setTextSize(24);title.setTextColor(Color.rgb(28,26,23));box.addView(title);
        status=new TextView(this);status.setTextSize(16);status.setPadding(0,40,0,40);box.addView(status);
        Button start=new Button(this);start.setText("启动自动化");start.setOnClickListener(v -> check());box.addView(start);
        Button manager=new Button(this);manager.setText("打开 Shizuku");manager.setOnClickListener(v -> {
            Intent intent=getPackageManager().getLaunchIntentForPackage("moe.shizuku.privileged.api");
            if(intent!=null)startActivity(intent);else status.setText("请先安装官方 Shizuku，然后通过无线调试启动它。");
        });box.addView(manager);
        Button view=new Button(this);view.setText("仅查看已保存数据");view.setOnClickListener(v -> openApp());box.addView(view);
        TextView note=new TextView(this);note.setText("自动化用于你主动发起的支付宝基金操作。手机重启后，请先在 Shizuku 中启动服务，再打开基金辅助。\n\n已通过电脑激活时，可直接进入应用。");note.setTextSize(14);note.setPadding(0,40,0,0);box.addView(note);
        setContentView(box);
        Shizuku.addBinderReceivedListenerSticky(received);
        Shizuku.addRequestPermissionResultListener(granted);
    }
    @Override protected void onResume() {super.onResume();if(status!=null)check();}
    void check() {
        if(launched||probing)return;
        probing=true;status.setText("正在检查自动化连接…");
        new Thread(() -> {
            boolean ready=ping();
            runOnUiThread(() -> {
                probing=false;if(isFinishing()||launched)return;
                if(ready){openApp();return;}
                if(!Shizuku.pingBinder()){status.setText("请先打开 Shizuku 并启动服务，再返回此页。");return;}
                if(Shizuku.checkSelfPermission()==PackageManager.PERMISSION_GRANTED)startBackend();
                else {status.setText("请在授权提示中允许基金辅助使用 Shizuku。");Shizuku.requestPermission(100);}
            });
        },"FundConnectionCheck").start();
    }
    void startBackend() {
        status.setText("正在启动自动化服务…");
        try {Shizuku.bindUserService(args,connection);poll(15000);}
        catch(Exception e) {status.setText("启动失败："+e.getMessage());}
    }
    void poll(long timeout) {
        if(probing)return;probing=true;
        new Thread(() -> {
            long end=SystemClock.uptimeMillis()+timeout;boolean ok=false;
            do {if(ping()){ok=true;break;}SystemClock.sleep(250);}while(SystemClock.uptimeMillis()<end);
            final boolean ready=ok;
            runOnUiThread(() -> {probing=false;if(isFinishing()||launched)return;if(ready)openApp();else status.setText("启动未完成。请确认 Shizuku 已启动，并暂时停止其他 UI 自动化工具后重试。");});
        },"FundConnectionWait").start();
    }
    static boolean ping() {
        return BridgeClient.ping();
    }
    void openApp() {
        if(launched)return;launched=true;
        startActivity(new Intent().setClassName(Bridge.APP,"com.stardust.auojs.inrt.SplashActivity"));finish();
    }
    @Override protected void onDestroy() {
        Shizuku.removeBinderReceivedListener(received);Shizuku.removeRequestPermissionResultListener(granted);
        super.onDestroy();
    }
}
