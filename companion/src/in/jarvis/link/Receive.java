package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.Bundle;
import java.util.*;

// A separate share target keeps untrusted intents out of the command router.
public final class Receive extends Activity {
    public void onCreate(Bundle state){
        super.onCreate(state);
        try{
            Intent i=getIntent();
            ArrayList<Uri> items=new ArrayList<>();
            ClipData clips=i.getClipData();
            if(clips!=null)for(int k=0;k<Math.min(30,clips.getItemCount());k++){
                Uri u=clips.getItemAt(k).getUri();
                if(u!=null&&"content".equals(u.getScheme()))items.add(u);
            }
            CharSequence text=i.getCharSequenceExtra(Intent.EXTRA_TEXT);
            Intent to=new Intent(this,Home.class);
            if(!items.isEmpty()){
                ClipData data=ClipData.newRawUri("Files",items.get(0));
                for(int k=1;k<items.size();k++)data.addItem(new ClipData.Item(items.get(k)));
                to.setClipData(data);
                to.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                to.putExtra("shareFiles",true);
            }else if(text!=null&&text.length()<=4096)to.putExtra("shareText",text.toString());
            startActivity(to);
        }finally{finish();}
    }
}
