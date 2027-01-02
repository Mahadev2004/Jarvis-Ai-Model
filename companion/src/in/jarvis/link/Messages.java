package in.jarvis.link;

import android.app.*;
import android.content.*;
import android.os.*;
import android.service.notification.StatusBarNotification;
import android.widget.*;
import java.util.*;

final class Messages {
    static String selected;
    static boolean eligible(Home h,StatusBarNotification n){
        String app=Alerts.apps.get(n.getPackageName());
        Notification note=n.getNotification();
        return app!=null&&Peer.prefs(h).getBoolean(app,false)&&!n.isOngoing()&&
            (note.flags&Notification.FLAG_GROUP_SUMMARY)==0&&note.visibility!=Notification.VISIBILITY_SECRET&&
            !h.getSystemService(KeyguardManager.class).isKeyguardLocked();
    }
    static String title(StatusBarNotification n){
        return Alerts.apps.get(n.getPackageName())+" · "+n.getNotification().extras.getCharSequence(Notification.EXTRA_TITLE,"Message");
    }
    static StatusBarNotification current(Home h,String key){
        try{
            for(StatusBarNotification n:Alerts.service.getActiveNotifications())
                if(eligible(h,n)&&(n.getKey()+"@"+n.getPostTime()).equals(key))return n;
        }catch(Exception ignored){}
        return null;
    }
    static void open(Home h){
        try{
            List<String> names=new ArrayList<>(),keys=new ArrayList<>();
            for(StatusBarNotification n:Alerts.service.getActiveNotifications())if(eligible(h,n)){
                names.add(title(n));keys.add(n.getKey()+"@"+n.getPostTime());
            }
            if(names.isEmpty()){h.result.setText("No alerts from enabled apps. Choose apps in Phone settings.");return;}
            new AlertDialog.Builder(h).setTitle("Private · on this phone only").setItems(names.toArray(new String[0]),(d,i)->show(h,keys.get(i))).show();
        }catch(Exception e){h.result.setText("Enable Android notification access and choose apps in Phone settings.");}
    }
    static void show(Home h,String key){
        StatusBarNotification n=current(h,key);
        if(n==null){h.result.setText("Notification expired.");return;}
        String text=n.getNotification().extras.getCharSequence(Notification.EXTRA_TEXT,"").toString();
        new AlertDialog.Builder(h).setTitle(title(n)).setMessage(text).setNegativeButton("Close",null)
            .setNeutralButton("Read aloud",(d,i)->{if(!h.ai.readPrivate(text))h.result.setText("Enable offline spoken replies in AI first.");})
            .setPositiveButton("Reply",(d,i)->compose(h,key,"")).show();
    }
    static void compose(Home h,String key,String draft){
        StatusBarNotification n=current(h,key);
        if(n==null){h.result.setText("Notification changed. Select again.");return;}
        EditText field=new EditText(h);field.setText(draft);
        new AlertDialog.Builder(h).setTitle("Reply to "+title(n)).setView(field).setNegativeButton("Cancel",null)
            .setNeutralButton("Dictate",(d,i)->{selected=key;h.dictate(84);})
            .setPositiveButton("Send",(d,i)->send(h,key,field.getText().toString().trim())).show();
    }
    static void send(Home h,String key,String text){
        StatusBarNotification n=current(h,key);
        if(n==null||text.isEmpty()||text.length()>1200){h.result.setText("Check notification and reply length.");return;}
        Notification.Action[] actions=n.getNotification().actions;
        if(actions!=null)for(Notification.Action a:actions){
            if(a.actionIntent==null||a.getRemoteInputs()==null||a.getSemanticAction()!=Notification.Action.SEMANTIC_ACTION_REPLY||
                !n.getPackageName().equals(a.actionIntent.getCreatorPackage()))continue;
            for(RemoteInput input:a.getRemoteInputs())if(input.getAllowFreeFormInput()){
                Bundle result=new Bundle();result.putCharSequence(input.getResultKey(),text);
                Intent data=new Intent();RemoteInput.addResultsToIntent(a.getRemoteInputs(),data,result);
                try{a.actionIntent.send(h,0,data);h.result.setText("Reply passed to the messaging app.");}
                catch(Exception e){h.result.setText("Reply unavailable. Open the messaging app.");}
                return;
            }
        }
        h.result.setText("No compatible inline reply. Open the messaging app.");
    }
}
