package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.provider.MediaStore;
import android.widget.*;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;
import org.json.*;
import java.io.*;
import java.util.*;

final class Controls {
    final Home h;
    Controls(Home h){this.h=h;}
    void open(){
        String[] opts={"Connection test","Specs & optimization","Remote address / VPN","Laptop media & lock","Ask laptop Ollama","Updates & repair","Phone notification settings"};
        new AlertDialog.Builder(h).setTitle("Devices · JARVIS Link").setItems(opts,(d,n)->{
            if(n==0)test();
            if(n==1)new AlertDialog.Builder(h).setTitle("Automatic profile").setMessage(Device.report(h)).setPositiveButton("Done",null).show();
            if(n==2)Routes.open(h);
            if(n==3)media();
            if(n==4)askLocal();
            if(n==5)Updates.check(h,true);
            if(n==6)h.settings();
        }).show();
    }
    void test(){
        h.result.setText("Checking the paired laptop…");
        Peer.io.execute(()->{
            try{
                JSONObject result=Peer.call(h,"health",new JSONObject());
                h.runOnUiThread(()->h.line("Link","Paired and verified. Enabled laptop controls: "+result.optJSONArray("enabled")+". Open F8 → Link controls to allow more."));
                h.share.status("Laptop verified");
            }catch(Exception e){
                Routes.recover(h);
                h.share.status(Peer.problem(e)+" · check F8, pairing or your VPN.");
            }
        });
    }
    void askLocal(){
        String s=h.entry.getText().toString().trim();
        if(s.length()<1||s.length()>4000){h.line("Link","Enter or dictate a question first.");return;}
        h.result.setText("Asking laptop Ollama…");
        h.share.run(()->{
            String reply=Peer.call(h,"ollama",new JSONObject().put("text",s)).getString("reply");
            h.runOnUiThread(()->{h.line("JARVIS",reply);h.result.setText("Local reply ready");});
        });
    }
    void media(){
        String[] labels={"Play / pause","Next","Previous","Volume +","Volume −","Mute","Find laptop","Lock laptop"};
        String[] actions={"play","next","previous","louder","quieter","mute","ring","lock"};
        new AlertDialog.Builder(h).setTitle("Laptop media · enable in F8").setItems(labels,(d,n)->{
            Runnable send=()->Peer.io.execute(()->{
                try{Peer.call(h,"input",new JSONObject().put("kind",actions[n]));h.share.status("Requested · "+labels[n]);}
                catch(Exception e){h.share.status(Peer.problem(e));}
            });
            if(n==7)new AlertDialog.Builder(h).setMessage("Lock your laptop now?").setNegativeButton("Cancel",null).setPositiveButton("Lock",(x,y)->send.run()).show();
            else send.run();
        }).show();
    }
    void vision(){
        String[] labels={"Phone camera → laptop","Microphone → laptop","Phone screen → laptop","View laptop screen & touchpad","View laptop webcam","Read document text","Stop phone screen sharing","Listen to laptop mic"};
        String[] actions={"camera","mic","screen","desktop","webcam","","","listen"};
        new AlertDialog.Builder(h).setTitle("Vision · enable access in laptop F8").setItems(labels,(d,n)->{
            if(n==6){h.stopService(new Intent(h,Projection.class));return;}
            if(n==5){h.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/*"),36);return;}
            if(Peer.base(h).isEmpty()){h.line("Link","Scan your laptop QR first.");return;}
            new AlertDialog.Builder(h).setTitle(labels[n]).setMessage("Paired laptop: "+Peer.base(h)+"\nOnly share what you intend. Stop screen sharing in Link or from its notification. Camera and microphone sharing stop when you leave the view.")
                .setNegativeButton("Cancel",null).setPositiveButton("Start",(x,y)->h.startActivity(new Intent(h,Lens.class).putExtra("mode",actions[n]))).show();
        }).show();
    }
    void ocr(Uri u){
        try{
            InputImage image=InputImage.fromFilePath(h,u);
            com.google.mlkit.vision.text.TextRecognizer r=TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
            r.process(image).addOnSuccessListener(t->{
                h.entry.setText(t.getText());h.line("Scan","Text extracted on device. Review it before sending.");
            }).addOnFailureListener(e->h.line("Scan","Could not read this image.")).addOnCompleteListener(t->r.close());
        }catch(Exception e){h.line("Scan","Cannot open document.");}
    }
}
