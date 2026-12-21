package com.goz.fundbridge;

import android.content.Context;
import android.os.Binder;
import android.os.Parcel;
import android.os.RemoteException;
import org.json.JSONObject;

/** Shizuku-managed shell process. Started only after the user's Shizuku grant. */
public final class UserService extends Binder {
    volatile Bridge bridge;
    final int allowedUid;
    public UserService(Context context) throws Exception {
        allowedUid=context.getPackageManager().getApplicationInfo(Bridge.APP,0).uid;
        new Thread(() -> {
            try {Bridge.retirePrevious(allowedUid);bridge=new Bridge(allowedUid);bridge.serve();System.exit(0);}
            catch(Exception e) {android.util.Log.e("FundAutomation","Backend stopped",e);System.exit(1);}
        },"FundBridgeServer").start();
    }
    @Override protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if(Binder.getCallingUid()!=allowedUid && Binder.getCallingUid()!=2000) throw new SecurityException("Unauthorized client");
        if(code==16777115) {System.exit(0);return true;}
        if(code!=1)return super.onTransact(code,data,reply,flags);
        data.enforceInterface(BridgeClient.DESCRIPTOR);
        String request=data.readString();String response;
        long identity=Binder.clearCallingIdentity();
        try {
            if(bridge==null)throw new IllegalStateException("自动化服务正在启动");
            if(request==null||request.length()>8192)throw new IllegalArgumentException("请求无效");
            response=new JSONObject().put("ok",true).put("result",bridge.execute(new JSONObject(request))).toString();
            if(response.length()>350000)throw new IllegalStateException("页面信息过大，请关闭浮层后重试");
        } catch(Exception e) {
            try {response=new JSONObject().put("ok",false).put("error",String.valueOf(e.getMessage())).toString();}
            catch(Exception ignored){response="{\"ok\":false,\"error\":\"Request failed\"}";}
        } finally {Binder.restoreCallingIdentity(identity);}
        reply.writeNoException();reply.writeString(response);return true;
    }
}
