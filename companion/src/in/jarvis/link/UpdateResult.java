package in.jarvis.link;
import android.content.*;
import android.content.pm.PackageInstaller;
import android.widget.Toast;
public class UpdateResult extends BroadcastReceiver{
    public void onReceive(Context c,Intent i){
        int status=i.getIntExtra(PackageInstaller.EXTRA_STATUS,PackageInstaller.STATUS_FAILURE);
        if(status==PackageInstaller.STATUS_PENDING_USER_ACTION){
            Intent next=i.getParcelableExtra(Intent.EXTRA_INTENT);
            if(next!=null)c.startActivity(next.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        }else Toast.makeText(c,status==PackageInstaller.STATUS_SUCCESS?"JARVIS updated":"Update did not complete",Toast.LENGTH_LONG).show();
    }
}
