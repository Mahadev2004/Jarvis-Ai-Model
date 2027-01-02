package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.os.SystemClock;
import android.widget.EditText;
import java.net.*;
import java.util.*;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

final class Routes {
    static long retryAt;
    static boolean allowed(String ip)throws Exception{
        if(ip==null||!ip.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}"))return false;
        InetAddress addr=InetAddress.getByName(ip);
        byte[] b=addr.getAddress();
        return addr.isSiteLocalAddress()||(b[0]==100&&(b[1]&255)>=64&&(b[1]&255)<=127);
    }
    static void online(Context c){ retryAt=0; }
    static boolean tryRoute(Context c,String ip){
        SharedPreferences p=Peer.prefs(c);
        String pin=p.getString("pin","");
        if(pin.length()!=64)return false;
        String route="https://"+ip+":8001";
        try{
            Peer.send(route,pin,"","hello",new JSONObject());
            if(!pin.equals(p.getString("pin","")))return false;
            p.edit().putString("base",route).apply();
            return true;
        }catch(Exception e){return false;}
    }
    static void recover(Context c){
        long now=SystemClock.elapsedRealtime();
        if(now<retryAt||Peer.base(c).isEmpty())return;
        retryAt=now+30000;
        SharedPreferences p=Peer.prefs(c);
        String vpn=p.getString("vpn","");
        if(!vpn.isEmpty()&&!Peer.base(c).contains("//"+vpn+":")&&tryRoute(c,vpn))return;
        try(DatagramSocket s=new DatagramSocket()){
            byte[] tag="JARVIS-LINK-1".getBytes(StandardCharsets.US_ASCII);
            s.setBroadcast(true);s.setSoTimeout(1100);
            s.send(new DatagramPacket(tag,tag.length,InetAddress.getByName("255.255.255.255"),45871));
            DatagramPacket packet=new DatagramPacket(new byte[64],64);
            s.receive(packet);
            String address=packet.getAddress().getHostAddress();
            if(packet.getLength()==tag.length&&Arrays.equals(tag,Arrays.copyOf(packet.getData(),tag.length))&&allowed(address))
                tryRoute(c,address);
        }catch(Exception ignored){}
    }
    static void open(Home h){
        EditText ip=new EditText(h);
        ip.setText(Peer.prefs(h).getString("vpn",""));
        ip.setHint("100.x.x.x or private IPv4");
        new AlertDialog.Builder(h).setTitle("Laptop connection")
            .setMessage(Peer.base(h)+"\nFor away access, connect both devices to your own VPN first. Enter the laptop’s private VPN address. No public ports. Clear to forget the fallback.")
            .setView(ip).setNegativeButton("Cancel",null).setPositiveButton("Verify",(d,i)->{
                String value=ip.getText().toString().trim();
                if(value.isEmpty()){Peer.prefs(h).edit().remove("vpn").apply();return;}
                Peer.io.execute(()->{
                    boolean ok=tryRoute(h,value);
                    if(ok)Peer.prefs(h).edit().putString("vpn",value).apply();
                    h.runOnUiThread(()->h.line("Link",ok?"Verified paired laptop.":"Could not verify. Check VPN, certificate and desktop update."));
                });
            }).show();
    }
}
