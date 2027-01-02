package in.jarvis.link;
import android.app.PendingIntent;
import android.content.Intent;
import android.service.quicksettings.TileService;
import android.os.Build;
public class Quick extends TileService {
    public void onClick(){
        Intent i=new Intent(this,Home.class).setAction("in.jarvis.link.voice").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        if(Build.VERSION.SDK_INT>=34)startActivityAndCollapse(PendingIntent.getActivity(this,90,i,PendingIntent.FLAG_IMMUTABLE));
        else startActivityAndCollapse(i);
    }
}
