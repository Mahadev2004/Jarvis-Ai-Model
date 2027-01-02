package in.jarvis.link;

import android.app.Instrumentation;
import android.os.Bundle;
import android.content.Context;
import org.json.JSONObject;
import java.io.IOException;

/** Installed only on a disposable emulator. Never part of the end-user APK. */
public final class BridgeTest extends Instrumentation {
    Bundle args;
    public void onCreate(Bundle arguments){super.onCreate(arguments);args=arguments;start();}
    static void check(boolean ok,String step){if(!ok)throw new AssertionError(step);}
    public void onStart(){
        Bundle result=new Bundle();
        try{
            Context c=getTargetContext();
            check("battery".equals(HandsFree.command("Hey Jarvis, battery",false)),"wake");
            check(HandsFree.command("battery",false)==null,"unarmed");
            check(Navigate.supported(new String[]{"Clock","Timer"})&&!Navigate.supported(new String[]{"Pay"}),"navigation");
            check(Device.tier(8200,8,90,false,30)==2,"fast");
            check(Device.tier(4096,4,90,false,230)==1,"balanced");
            check(Device.tier(8192,8,15,false,10)==0,"battery");
            check(Device.tier(8192,8,90,true,10)==0,"heat");
            check(Device.tier(8192,8,90,false,650)==0,"network");
            check(Device.tier(2048,8,90,false,10)==0,"ram");
            check(Routes.allowed("100.90.3.1")&&!Routes.allowed("8.8.8.8"),"route");
            String qr="https://10.0.2.2:8001/auto-login?key=TESTONLY#pin="+args.getString("pin")+"&proof="+args.getString("proof");
            try{Peer.send("https://10.0.2.2:8001","0".repeat(64),"","hello",new JSONObject());throw new AssertionError("pin bypass");}
            catch(IOException expected){}
            Peer.pair(c,qr);
            check(Peer.call(c,"health",new JSONObject()).getInt("version")==6,"auth");
            check(Peer.call(c,"poll",new JSONObject()).has("tasks"),"poll");
            check(Peer.call(c,"display",new JSONObject().put("kind","webcam")).getString("data").equals("YWJj"),"preview");
            Peer.call(c,"stream",new JSONObject().put("kind","camera").put("data","/9j/2Q=="));
            Peer.call(c,"clip",new JSONObject().put("text","from emulator"));
            check(Peer.call(c,"paste",new JSONObject()).getString("text").equals("from test"),"clipboard");
            JSONObject meta=new JSONObject().put("id","a".repeat(32)).put("name","test.txt").put("size",3);
            Peer.call(c,"offer",meta);
            Peer.call(c,"push",meta.put("offset",0).put("data","YWJj").put("sha",Share.hash(new byte[]{97,98,99})));
            check(Peer.call(c,"finish",meta).has("saved"),"file");
            Peer.call(c,"forget",new JSONObject());
            try{Peer.call(c,"health",new JSONObject());throw new AssertionError("revoked");}catch(IOException expected){}
            result.putString("status","BRIDGE_OK");
        }catch(Throwable t){
            android.util.Log.e("BridgeTest","Test failed",t);
            result.putString("status",t.toString());
        }
        finish(-1,result);
    }
}
