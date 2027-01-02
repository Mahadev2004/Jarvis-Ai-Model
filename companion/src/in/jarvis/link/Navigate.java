package in.jarvis.link;

import android.app.*;
import android.content.*;
import android.os.*;
import android.view.accessibility.*;
import android.widget.*;
import java.util.*;

/** On-device exact label navigation. No remote triggers, arbitrary text entry or screen uploads. */
final class Navigate {
    static final Set<String> labels=new HashSet<>(Arrays.asList("clock","world clock","alarm","alarms","timer","stopwatch","bedtime","history","scientific","basic","calendar","week","day","month","year","today","agenda","albums","photos","library","collections","favorites","recents","recent","images","videos","downloads","documents","audio","browse","home","playlists","songs","artists","genres","podcasts","search","explore"));
    static boolean supported(String[] steps){
        if(steps.length==0||steps.length>8)return false;
        for(String s:steps)if(!labels.contains(s.trim().toLowerCase(Locale.ROOT)))return false;
        return true;
    }
    static void choose(Home h){
        if(Touch.instance==null){Touch.choose(h);return;}
        EditText input=new EditText(h);input.setHint("Clock then Timer");
        new AlertDialog.Builder(h).setTitle("Navigate the previous app").setView(input)
          .setMessage("Enter up to eight exact English navigation labels separated by then. Only navigation tabs are supported. Avoid sensitive apps. Reopen Link to stop.")
          .setNegativeButton("Cancel",null).setPositiveButton("Review",(d,i)->{
            String[] steps=input.getText().toString().split("(?i) +then +",-1);
            if(!supported(steps)){h.result.setText("Use supported labels like Albums, History, Timer or Week.");return;}
            new AlertDialog.Builder(h).setTitle("Start after 4 seconds?").setMessage(String.join(" → ",steps))
              .setNegativeButton("Cancel",null).setPositiveButton("Start",(a,b)->{
                Touch t=Touch.instance;
                if(t==null||t.pending||!h.moveTaskToBack(true))return;
                t.pending=true;
                t.ui.postDelayed(()->step(t,steps,0,null),4000);
              }).show();
          }).show();
    }
    static void step(Touch t,String[] steps,int index,String expected){
        if(!t.pending)return;
        try{
            if(t!=Touch.instance||Peer.home!=null||t.getSystemService(KeyguardManager.class).isKeyguardLocked()||
              !t.getSystemService(PowerManager.class).isInteractive())throw new IllegalStateException();
            AccessibilityNodeInfo root=t.getRootInActiveWindow();
            String app=root.getPackageName().toString();
            if((expected!=null&&!app.equals(expected))||app.equals(t.getPackageName())||
                !app.matches(".*[.](deskclock|clock|calendar|calculator|calculator2|photos|gallery|gallery3d|music|documentsui|files|filesgo)$"))throw new IllegalStateException();
            String label=steps[index].trim();
            AccessibilityNodeInfo found=null;
            for(AccessibilityNodeInfo n:root.findAccessibilityNodeInfosByText(label)){
                if(!n.isVisibleToUser()||n.isPassword()||n.isEditable()||!n.isEnabled()||
                    (!label.equalsIgnoreCase(String.valueOf(n.getText()))&&!label.equalsIgnoreCase(String.valueOf(n.getContentDescription()))))continue;
                if(found!=null)throw new IllegalStateException();
                found=n;
            }
            if(found==null||!found.isClickable()||!app.contentEquals(found.getPackageName())||
               !found.performAction(AccessibilityNodeInfo.ACTION_CLICK))throw new IllegalStateException();
            if(index+1<steps.length)t.ui.postDelayed(()->step(t,steps,index+1,app),1300);
            else{t.cancel();Toast.makeText(t,"Navigation finished",Toast.LENGTH_SHORT).show();}
        }catch(Exception e){t.cancel();Toast.makeText(t,"Stopped · check app and unique clickable labels",Toast.LENGTH_LONG).show();}
    }
}
