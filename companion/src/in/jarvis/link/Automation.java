package in.jarvis.link;

import android.app.*;
import android.os.*;
import android.content.*;
import android.speech.RecognizerIntent;
import java.util.*;

/** Local, visible automation only. No external request may start a routine. */
final class Automation {
    private final Home h;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final SharedPreferences prefs;
    private final BatteryManager battery;
    private String[] steps;
    private int index;
    private boolean active;
    private String trigger="";
    private boolean previous;

    Automation(Home home){
        h=home;
        prefs=h.getSharedPreferences("routines",0);
        battery=h.getSystemService(BatteryManager.class);
    }
    void menu(){
        String[] names={"Speak a routine","Run editor or saved name","When charging starts","When unplugged","When battery drops to 20%","Guided swipes","Stop automation"};
        new AlertDialog.Builder(h).setTitle("On-device automation")
          .setItems(names,(d,i)->{
            if(i==0){
                try{h.startActivityForResult(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true),12);}
                catch(Exception ex){h.line("Pilot","Speech recognition unavailable.");}
            }else if(i==1)h.pilot();
            else if(i==5)Touch.choose(h);
            else if(i==6)stop(true);
            else{
                ArrayList<String> keys=new ArrayList<>(prefs.getAll().keySet());
                if(keys.isEmpty()){h.line("Pilot","Save a routine in Pilot first.");return;}
                new AlertDialog.Builder(h).setTitle(names[i]).setItems(keys.toArray(new String[0]),(a,b)->{
                    String sequence=prefs.getString(keys.get(b),"");
                    String[] actions=sequence.split("(?i) +then +",-1);
                    if(actions.length>8){h.line("Pilot","Use at most eight steps.");return;}
                    for(String s:actions)if(!s.trim().toLowerCase(Locale.ROOT).matches("battery|volume ([0-9]{1,2}|100)%?|play pause|next track|previous track|wait ([1-9]|[12][0-9]|30)")){
                        h.line("Pilot","For battery events use only battery, volume, media or wait steps.");return;
                    }
                    new AlertDialog.Builder(h).setTitle("Arm once while Link stays open?")
                        .setMessage(names[i]+"\n"+sequence+"\nLeaving Link cancels this rule.")
                        .setPositiveButton("Arm",(x,y)->{
                            stop(false);trigger=names[i];previous=condition(i);
                            h.line("Pilot","Waiting · "+trigger+". Tap Stop to cancel.");
                            main.postDelayed(new Runnable(){public void run(){
                                if(trigger.isEmpty()||Peer.home!=h)return;
                                boolean now=condition(i);
                                if(now&&!previous){runSteps(actions);return;}
                                previous=now;main.postDelayed(this,3000);
                            }},3000);
                        }).setNegativeButton("Cancel",null).show();
                }).show();
            }
        }).show();
    }
    private boolean condition(int id){
        if(id==2)return battery.isCharging();
        if(id==3)return !battery.isCharging();
        int level=battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
        return level>=0&&level<=20;
    }
    void runSteps(String[] actions){
        stop(false);
        steps=actions.clone();index=0;active=true;
        h.line("Pilot","Starting in one second. Tap Stop to cancel.");
        main.postDelayed(this::next,1000);
    }
    private void next(){
        if(!active||Peer.home!=h||h.getSystemService(KeyguardManager.class).isKeyguardLocked()){
            stop(false);return;
        }
        if(index==steps.length){stop(false);h.line("Pilot","Routine finished.");return;}
        String cmd=steps[index++].trim();
        h.line("Pilot",index+" / "+steps.length+" · "+cmd);
        int delay=650;
        if(cmd.toLowerCase(Locale.ROOT).startsWith("wait "))delay=1000*Integer.parseInt(cmd.substring(5));
        else if(!h.executeLocal(cmd)){stop(true);return;}
        main.postDelayed(this::next,delay);
    }
    void stop(boolean show){
        active=false;trigger="";main.removeCallbacksAndMessages(null);
        if(show)h.line("Pilot","Automation stopped.");
    }
}
