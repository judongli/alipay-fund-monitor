package com.goz.fundbridge;

import android.os.IBinder;
import android.os.Parcel;
import org.json.JSONObject;

/** Application-side Shizuku Binder client shared by the launcher and script. */
public final class BridgeClient {
    static final String DESCRIPTOR="com.goz.fundbridge.Automation";
    private static volatile IBinder service;
    public static void connect(IBinder binder) {service=binder;}
    public static String request(String json) throws Exception {
        IBinder binder=service;
        if(binder==null||!binder.isBinderAlive())throw new IllegalStateException("请重新打开基金辅助连接 Shizuku");
        Parcel data=Parcel.obtain(),reply=Parcel.obtain();
        try {
            data.writeInterfaceToken(DESCRIPTOR);data.writeString(json);
            if(!binder.transact(1,data,reply,0))throw new IllegalStateException("自动化服务版本不兼容");
            reply.readException();return reply.readString();
        } finally {data.recycle();reply.recycle();}
    }
    public static boolean ping() {
        try {
            JSONObject response=new JSONObject(request("{\"op\":\"ping\"}"));
            JSONObject result=response.optJSONObject("result");
            return response.optBoolean("ok")&&result!=null&&result.optInt("version")==1
                &&result.optInt("uid")==2000&&result.optInt("clientUid")==android.os.Process.myUid();
        } catch(Exception e){return false;}
    }
}
