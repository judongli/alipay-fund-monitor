package com.goz.fundbridge;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.lang.reflect.Constructor;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/** User-started local automation backend. No network listener or arbitrary shell API. */
public final class Bridge {
    static final String SOCKET = "com.goz.fundmonitor.automation.v1";
    static final String APP = "com.goz.fundmonitor";
    static final String ALIPAY = "com.eg.android.AlipayGphone";
    final UiAutomation automation;
    final int allowedUid;
    final Map<Long, NodeRef> refs = new LinkedHashMap<>();
    long nextId = 1;
    volatile boolean running = true;

    static final class NodeRef {
        final AccessibilityNodeInfo node;
        final String text, desc, id, pkg;
        final long created = SystemClock.uptimeMillis();
        NodeRef(AccessibilityNodeInfo n) {
            node=n; text=str(n.getText()); desc=str(n.getContentDescription());
            id=str(n.getViewIdResourceName()); pkg=str(n.getPackageName());
        }
        boolean valid() {
            return SystemClock.uptimeMillis()-created < 20000 && node.refresh()
                && text.equals(str(node.getText())) && desc.equals(str(node.getContentDescription()))
                && id.equals(str(node.getViewIdResourceName())) && pkg.equals(str(node.getPackageName()));
        }
    }

    public Bridge(int uid) throws Exception {
        allowedUid=uid;
        HandlerThread thread = new HandlerThread("FundAutomation");
        thread.start();
        Class<?> iface = Class.forName("android.app.IUiAutomationConnection");
        Constructor<?> constructor = UiAutomation.class.getDeclaredConstructor(android.os.Looper.class, iface);
        constructor.setAccessible(true);
        Object connection = Class.forName("android.app.UiAutomationConnection").getDeclaredConstructor().newInstance();
        automation=(UiAutomation) constructor.newInstance(thread.getLooper(),connection);
        UiAutomation.class.getMethod("connect",int.class).invoke(automation,UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES);
        AccessibilityServiceInfo info=automation.getServiceInfo();
        info.flags |= AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS
            | AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
            | AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
        automation.setServiceInfo(info);
    }

    static String str(CharSequence s) {return s==null?"":s.toString();}
    static JSONObject localRequest(JSONObject request) throws Exception {
        try(LocalSocket socket=new LocalSocket()) {
            socket.connect(new LocalSocketAddress(SOCKET));socket.setSoTimeout(1500);
            if(socket.getPeerCredentials().getUid()!=2000)throw new SecurityException("Unexpected backend UID");
            socket.getOutputStream().write((request.toString()+"\n").getBytes(StandardCharsets.UTF_8));
            return new JSONObject(new BufferedReader(new InputStreamReader(socket.getInputStream(),StandardCharsets.UTF_8)).readLine());
        }
    }
    static void retirePrevious(int clientUid) throws Exception {
        JSONObject previous;
        try {previous=localRequest(new JSONObject().put("op","ping"));}
        catch(IOException e){return;}
        JSONObject info=previous.optJSONObject("result");
        if(!previous.optBoolean("ok")||info==null||info.optInt("uid")!=2000||info.optInt("clientUid")!=clientUid)
            throw new SecurityException("Existing backend does not match this application");
        localRequest(new JSONObject().put("op","stop"));
        // A Shizuku restart leaves daemon UserServices alive; retire only our own.
        long until=SystemClock.uptimeMillis()+5000;
        do {
            SystemClock.sleep(150);
            try {localRequest(new JSONObject().put("op","ping"));}
            catch(IOException e){SystemClock.sleep(150);return;}
        } while(SystemClock.uptimeMillis()<until);
        throw new IllegalStateException("旧自动化服务尚未退出，请稍后重试");
    }
    static boolean permitted(String pkg) {return APP.equals(pkg)||ALIPAY.equals(pkg);}
    AccessibilityNodeInfo root() {
        AccessibilityNodeInfo root=automation.getRootInActiveWindow();
        if(root==null) throw new IllegalStateException("当前窗口尚未就绪，请解锁手机后重试");
        return root;
    }
    String foreground() {
        AccessibilityNodeInfo r=root();
        try{return str(r.getPackageName());}finally{r.recycle();}
    }
    void checkTarget(String pkg) {
        if(!permitted(pkg)) throw new SecurityException("仅允许操作基金辅助和支付宝");
        if(!pkg.equals(foreground())) throw new IllegalStateException("前台页面已变化，操作已停止");
    }
    void expireRefs() {
        java.util.Iterator<NodeRef> it=refs.values().iterator();
        while(it.hasNext()) {
            NodeRef ref=it.next();
            if(refs.size()>12000 || SystemClock.uptimeMillis()-ref.created>20000) {ref.node.recycle();it.remove();}
        }
    }
    long walk(AccessibilityNodeInfo n, long parent, JSONArray rows, int depth) throws Exception {
        if(rows.length()>=6000 || depth>80) {n.recycle();return -1;}
        long handle=nextId++;
        refs.put(handle,new NodeRef(n));
        Rect b=new Rect();n.getBoundsInScreen(b);
        JSONObject row=new JSONObject().put("handle",handle).put("parent",parent)
            .put("text",n.isPassword()?"":str(n.getText())).put("desc",n.isPassword()?"":str(n.getContentDescription()))
            .put("id",str(n.getViewIdResourceName())).put("className",str(n.getClassName()))
            .put("packageName",str(n.getPackageName())).put("clickable",n.isClickable())
            .put("enabled",n.isEnabled()).put("visible",n.isVisibleToUser())
            .put("bounds",new JSONArray(new int[]{b.left,b.top,b.right,b.bottom}));
        rows.put(row);
        for(int i=0;i<n.getChildCount();i++) {
            AccessibilityNodeInfo child=n.getChild(i);
            if(child!=null) walk(child,handle,rows,depth+1);
        }
        return handle;
    }
    boolean inject(int action,long down,long now,float x,float y) {
        MotionEvent event=MotionEvent.obtain(down,now,action,x,y,0);
        event.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        try{return automation.injectInputEvent(event,true);}finally{event.recycle();}
    }
    synchronized Object execute(JSONObject q) throws Exception {
        String op=q.getString("op");
        if("ping".equals(op)) return new JSONObject().put("version",1).put("uid",android.os.Process.myUid()).put("clientUid",allowedUid);
        if("foreground".equals(op)) return foreground();
        if("stop".equals(op)) {running=false;return true;}
        if("snapshot".equals(op)) {
            expireRefs();AccessibilityNodeInfo r=root();String pkg=str(r.getPackageName());
            if(!permitted(pkg)) {r.recycle();return new JSONObject().put("packageName",pkg).put("nodes",new JSONArray());}
            JSONArray nodes=new JSONArray();walk(r,0,nodes,0);
            return new JSONObject().put("packageName",pkg).put("nodes",nodes);
        }
        String pkg=q.getString("packageName");checkTarget(pkg);
        if("nodeClick".equals(op)) {
            NodeRef ref=refs.get(q.getLong("handle"));
            if(ref==null || !ref.pkg.equals(pkg) || !ref.valid()) throw new IllegalStateException("控件已失效，请重新查找");
            return ref.node.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        }
        if("back".equals(op)) return automation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK);
        if("tap".equals(op) || "swipe".equals(op)) {
            float x=(float)q.getDouble("x"), y=(float)q.getDouble("y");
            if(!Float.isFinite(x)||!Float.isFinite(y)||x<0||y<0) throw new IllegalArgumentException("无效坐标");
            long down=SystemClock.uptimeMillis();boolean ok=inject(MotionEvent.ACTION_DOWN,down,down,x,y);
            try {
                int duration="tap".equals(op)?60:Math.max(100,Math.min(3000,q.optInt("duration",400)));
                float x2=(float)q.optDouble("x2",x),y2=(float)q.optDouble("y2",y);
                int count=Math.max(1,duration/16);
                for(int i=1;i<=count;i++) {
                    SystemClock.sleep(duration/count);
                    if("swipe".equals(op)) ok &= inject(MotionEvent.ACTION_MOVE,down,SystemClock.uptimeMillis(),x+(x2-x)*i/count,y+(y2-y)*i/count);
                }
                ok &= inject(MotionEvent.ACTION_UP,down,SystemClock.uptimeMillis(),x2,y2);
                return ok;
            } catch(Throwable e) {inject(MotionEvent.ACTION_CANCEL,down,SystemClock.uptimeMillis(),x,y);throw e;}
        }
        throw new IllegalArgumentException("不支持的操作: "+op);
    }
    public void serve() throws Exception {
        try(LocalServerSocket server=new LocalServerSocket(SOCKET)) {
            System.out.println("Fund automation ready; allowed uid="+allowedUid);
            while(running) {
                try(LocalSocket client=server.accept()) {
                    int uid=client.getPeerCredentials().getUid();
                    if(uid!=allowedUid && uid!=2000) continue;
                    client.setSoTimeout(10000);
                    BufferedReader reader=new BufferedReader(new InputStreamReader(client.getInputStream(),StandardCharsets.UTF_8));
                    String line=reader.readLine();JSONObject result;
                    try {
                        if(line==null || line.length()>8192) throw new IllegalArgumentException("请求无效");
                        result=new JSONObject().put("ok",true).put("result",execute(new JSONObject(line)));
                    } catch(Exception e) {result=new JSONObject().put("ok",false).put("error",str(e.getMessage()));}
                    client.getOutputStream().write((result.toString()+"\n").getBytes(StandardCharsets.UTF_8));
                    client.getOutputStream().flush();
                } catch(IOException e) {System.err.println("Local client disconnected");}
            }
        } finally {UiAutomation.class.getMethod("disconnect").invoke(automation);}
    }
    public static void main(String[] args) throws Exception {
        if(args.length>0 && "client".equals(args[0])) {
            try(LocalSocket socket=new LocalSocket()) {
                socket.connect(new LocalSocketAddress(SOCKET));socket.setSoTimeout(20000);
                String request=args.length>1?args[1]:new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8)).readLine();
                socket.getOutputStream().write((request+"\n").getBytes(StandardCharsets.UTF_8));
                System.out.println(new BufferedReader(new InputStreamReader(socket.getInputStream(),StandardCharsets.UTF_8)).readLine());
            }
            return;
        }
        if(args.length!=1) throw new IllegalArgumentException("Expected authorized app UID");
        android.os.Looper.prepareMainLooper();
        new Thread(() -> {
            try {new Bridge(Integer.parseInt(args[0])).serve();System.exit(0);}
            catch(Exception e) {e.printStackTrace();System.exit(1);}
        },"FundBridgeServer").start();
        android.os.Looper.loop();
    }
}
