package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.media.*;
import android.os.*;
import android.provider.*;
import android.service.notification.*;
import org.json.*;
import java.util.*;

public class Alerts extends NotificationListenerService{
    static final Map<String,String> apps=new LinkedHashMap<>();
    static {
        apps.put("com.whatsapp","whatsapp");apps.put("com.google.android.apps.messaging","messages");
        apps.put("com.google.android.gm","gmail");apps.put("org.telegram.messenger","telegram");
        apps.put("org.thoughtcrime.securesms","signal");apps.put("com.Slack","slack");
        apps.put("com.instagram.android","instagram");apps.put("com.google.android.calendar","calendar");
        apps.put("com.microsoft.teams","teams");
    }
    static Alerts service;
    public void onListenerConnected(){service=this;Peer.listener=true;Peer.start(this);}
    public void onListenerDisconnected(){service=null;Peer.listener=false;}
    private final Map<String,Long> last=new HashMap<>();
    public void onNotificationPosted(StatusBarNotification entry){
        String app=apps.get(entry.getPackageName());
        if(app==null||entry.isOngoing()||Peer.base(this).isEmpty()||!Peer.prefs(this).getBoolean(app,false))return;
        Notification note=entry.getNotification();
        if(note.visibility==Notification.VISIBILITY_SECRET||(note.flags&Notification.FLAG_GROUP_SUMMARY)!=0)return;
        long now=SystemClock.elapsedRealtime();
        if(now-last.getOrDefault(app,-5000L)<4000)return;
        last.put(app,now);
        Peer.io.execute(()->{
            if(!Peer.prefs(this).getBoolean(app,false)||SystemClock.elapsedRealtime()-now>12000)return;
            try{Peer.call(this,"notice",new JSONObject().put("app",app));}catch(Exception ignored){}
        });
    }
    static void action(Context c,JSONObject task){
        String a=task.optString("action");
        Intent intent=null;
        String label;
        switch(a){
            case "share":case "media":case "camera":case "screen":case "mic":
                label="Review "+a+" request";
                intent=new Intent(c,Home.class).setAction("in.jarvis.link."+(a.equals("media")||a.equals("share")?a:"vision"));break;
            case "unlock_alert":
                label="Windows unlocked · "+java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT,java.text.DateFormat.SHORT).format(new Date(task.optLong("time")*1000L));
                intent=new Intent(c,Home.class);break;
            case "find":
                Peer.ui.post(()->{
                    try{
                        Ringtone r=RingtoneManager.getRingtone(c,RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE));
                        if(r!=null){r.play();Peer.ui.postDelayed(r::stop,6500);}
                    }catch(Exception ignored){}
                });
                label="Find phone";intent=new Intent(c,Home.class);break;
            case "wifi":label="Open Wi-Fi settings";intent=new Intent(Settings.ACTION_WIFI_SETTINGS);break;
            case "clock":label="Open Clock";intent=new Intent(AlarmClock.ACTION_SHOW_ALARMS);break;
            case "timer":
                int m=task.optInt("minutes",0);
                if(m<1||m>120)return;
                label="Set "+m+" minute timer";
                intent=new Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH,m*60).putExtra(AlarmClock.EXTRA_SKIP_UI,false);break;
            case "whatsapp":label="Open WhatsApp";intent=c.getPackageManager().getLaunchIntentForPackage("com.whatsapp");break;
            default:return;
        }
        if(intent==null)return;
        NotificationManager manager=c.getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel("requests","Laptop requests",NotificationManager.IMPORTANCE_HIGH));
        int id=(int)SystemClock.uptimeMillis();
        PendingIntent confirm=PendingIntent.getActivity(c,id,intent,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_ONE_SHOT);
        Notification n=new Notification.Builder(c,"requests").setContentTitle("JARVIS  ·  "+label).setContentText("Requested from your paired laptop")
            .setSmallIcon(R.drawable.orb).setContentIntent(confirm).setTimeoutAfter(a.equals("unlock_alert")?86400000:60000).setAutoCancel(true).setVisibility(Notification.VISIBILITY_PRIVATE).build();
        try{manager.notify(id,n);}catch(SecurityException ignored){}
    }
}
