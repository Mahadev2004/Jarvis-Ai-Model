package in.jarvis.link;

import android.accessibilityservice.*;
import android.app.*;
import android.content.*;
import android.graphics.Path;
import android.os.*;
import android.view.accessibility.AccessibilityEvent;
import android.widget.Toast;

/** One manual gesture at a time. No event subscriptions, view access or network commands. */
public final class Touch extends AccessibilityService {
    private static Touch instance;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private boolean pending;
    public void onServiceConnected(){instance=this;}
    public void onAccessibilityEvent(AccessibilityEvent event){}
    public void onInterrupt(){cancel();}
    public void onDestroy(){cancel();if(instance==this)instance=null;super.onDestroy();}
    private void cancel(){pending=false;ui.removeCallbacksAndMessages(null);}
    static void choose(Home home){
        Touch service=instance;
        if(service==null){
            new AlertDialog.Builder(home).setTitle("Optional Android touch controls")
                .setMessage("Enable JARVIS Touch in Accessibility for one approved swipe or centre tap at a time. This permission can operate other apps. JARVIS requests no screen text and accepts no remote gestures. Disable it any time in Settings.")
                .setNegativeButton("Cancel",null).setPositiveButton("Settings",(d,i)->{
                    try{home.startActivity(new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS));}
                    catch(Exception e){home.line("Phone","Accessibility settings unavailable.");}
                }).show();
            return;
        }
        if(service.pending){service.cancel();home.line("Phone","Gesture cancelled.");return;}
        String[] names={"Swipe up","Swipe down","Swipe left","Swipe right","Tap centre"};
        new AlertDialog.Builder(home).setTitle("One gesture in your previous app")
            .setItems(names,(d,index)->new AlertDialog.Builder(home)
                .setTitle(names[index]+" in 4 seconds?")
                .setMessage("Returns to your previous screen. Verify the target first. Avoid sensitive screens. Reopen JARVIS Link to cancel.")
                .setNegativeButton("Cancel",null).setPositiveButton("Start",(a,b)->{
                    if(service!=instance||!home.moveTaskToBack(true))return;
                    service.pending=true;
                    service.ui.postDelayed(()->service.perform(index),4000);
                }).show()).show();
    }
    static void returning(){if(instance!=null)instance.cancel();}
    private void perform(int index){
        pending=false;
        if(instance!=this||homeVisible()||getSystemService(KeyguardManager.class).isKeyguardLocked()
            ||!getSystemService(PowerManager.class).isInteractive())return;
        android.util.DisplayMetrics size=getResources().getDisplayMetrics();
        float x=size.widthPixels*.5f,y=size.heightPixels*.5f;
        float dx=index==2?x*.4f:index==3?-x*.4f:0;
        float dy=index==0?y*.35f:index==1?-y*.35f:0;
        Path path=new Path();path.moveTo(x+dx,y+dy);
        if(index!=4)path.lineTo(x-dx,y-dy);
        GestureDescription gesture=new GestureDescription.Builder().addStroke(
            new GestureDescription.StrokeDescription(path,0,index==4?70:350)).build();
        if(!dispatchGesture(gesture,null,null))Toast.makeText(this,"Gesture unavailable",Toast.LENGTH_SHORT).show();
    }
    private boolean homeVisible(){return Peer.home!=null;}
}
