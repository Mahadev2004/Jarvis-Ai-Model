package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.os.*;
import android.net.*;
import android.hardware.camera2.*;
import java.util.*;

final class Device {
    static volatile long latency;
    static int level(Context c){
        return c.getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
    }
    static long memory(Context c){
        ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
        c.getSystemService(ActivityManager.class).getMemoryInfo(m);
        return m.totalMem/1048576;
    }
    static int tier(long mb,int cpu,int battery,boolean limited,long ms){
        if(limited||mb<3400||cpu<4||(battery>=0&&battery<20)||ms>450)return 0;
        return mb>=6800&&cpu>=6&&ms<180?2:1;
    }
    static int tier(Context c){
        PowerManager p=c.getSystemService(PowerManager.class);
        boolean limit=p.isPowerSaveMode()||c.getSystemService(ActivityManager.class).isLowRamDevice()
            ||c.getSystemService(ConnectivityManager.class).isActiveNetworkMetered()
            ||(Build.VERSION.SDK_INT>=29&&p.getCurrentThermalStatus()>=PowerManager.THERMAL_STATUS_MODERATE);
        return tier(memory(c),Runtime.getRuntime().availableProcessors(),level(c),limit,latency);
    }
    static int width(Context c){return new int[]{320,480,720}[tier(c)];}
    static int chunk(Context c){return new int[]{49152,98304,196608}[tier(c)];}
    static int interval(Context c){return new int[]{8,4,2}[tier(c)];}
    static String report(Context c){
        int cameras=0;
        try{cameras=c.getSystemService(CameraManager.class).getCameraIdList().length;}catch(Exception ignored){}
        return Build.MANUFACTURER+" "+Build.MODEL+"  ·  Android "+Build.VERSION.RELEASE+
            "\n"+memory(c)+" MB RAM  ·  "+Runtime.getRuntime().availableProcessors()+" CPU cores"+
            "\n"+Build.SUPPORTED_ABIS[0]+"  ·  "+cameras+" camera IDs  ·  "+level(c)+"% battery"+
            "\n"+(c.getFilesDir().getUsableSpace()/1048576)+" MB storage free"+
            "\n\n"+new String[]{"Economy","Balanced","Performance"}[tier(c)]+"  ·  "+width(c)+"px preview"+
            "\n"+chunk(c)/1024+" KB per transfer block  ·  "+interval(c)+"s foreground polling"+
            "\nAdapts to network, heat, battery and hardware. Specs stay on this phone.";
    }
}
