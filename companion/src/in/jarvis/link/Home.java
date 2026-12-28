package in.jarvis.link;
import android.app.*;
import android.os.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.view.*;
import android.widget.*;
import android.graphics.drawable.GradientDrawable;
import android.Manifest;
import org.json.*;
import java.util.*;

public class Home extends Activity {
    TextView status,history;
    Button pair,options,send;
    EditText entry;
    ScrollView scroll;
    int dp(int x){return (int)(getResources().getDisplayMetrics().density*x);}
    TextView label(String s,int size,int color){
        TextView v=new TextView(this);v.setText(s);v.setTextColor(color);v.setTextSize(size);v.setPadding(0,dp(8),0,dp(8));return v;
    }
    GradientDrawable surface(int color){
        GradientDrawable g=new GradientDrawable();g.setCornerRadius(dp(22));g.setColor(color);return g;
    }
    Button button(String title,View.OnClickListener action){
        Button b=new Button(this);b.setAllCaps(false);b.setText(title);b.setTextSize(14);b.setMinWidth(0);
        b.setTextColor(0xffdcf4ff);b.setBackground(surface(0xff1e2542));b.setPadding(dp(15),dp(9),dp(15),dp(9));b.setOnClickListener(action);return b;
    }
    LinearLayout row(LinearLayout parent){
        LinearLayout row=new LinearLayout(this);row.setGravity(Gravity.CENTER_VERTICAL);row.setPadding(0,dp(6),0,dp(6));parent.addView(row,new LinearLayout.LayoutParams(-1,-2));return row;
    }
    void line(String name,String s){
        String old=history.getText().toString();if(old.length()>18000)old=old.substring(old.length()-13000);
        history.setText(old+"\n\n"+name+"\n"+s);scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));
    }
    void refresh(){
        boolean active=!Peer.base(this).isEmpty();
        pair.setText(active?"Pair again":"Scan laptop QR");
        status.setText(active?"Connecting to "+Peer.base(this):"Ready to pair");
        options.setVisibility(active?View.VISIBLE:View.GONE);
        send.setEnabled(active);
    }
    public void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(0xff070a16);
        root.setOnApplyWindowInsetsListener((v,in)->{
            int bottom=in.getSystemWindowInsetBottom();
            if(Build.VERSION.SDK_INT>=30)bottom=in.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()).bottom;
            v.setPadding(dp(18),dp(16)+in.getSystemWindowInsetTop(),dp(18),dp(12)+bottom);return in;
        });
        setContentView(root);
        root.addView(label("J A R V I S    /    L I N K",19,0xfff4f7ff));
        status=label("",14,0xff80dfed);root.addView(status);
        LinearLayout top=row(root);
        pair=button("",v->scan());
        top.addView(pair);top.addView(new Space(this),new LinearLayout.LayoutParams(0,1,1));
        options=button("Phone settings",v->settings());top.addView(options);
        scroll=new ScrollView(this);
        history=label("Open Pair phone on your laptop and scan its QR here. Both devices must be on the same private network.\n\nCommands go to the running desktop assistant. Review dictated text before sending.",16,0xffc9d4eb);
        history.setLineSpacing(dp(3),1);scroll.addView(history);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        entry=new EditText(this);entry.setBackground(surface(0xff11182b));entry.setHint("Ask your laptop…");entry.setMaxLines(4);entry.setTextSize(17);entry.setPadding(dp(16),dp(14),dp(16),dp(14));root.addView(entry);
        LinearLayout bottom=row(root);
        bottom.addView(button("Dictate",v->{
            try{startActivityForResult(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true),2);}
            catch(Exception e){line("Voice","No Android speech recogniser available.");}
        }));
        bottom.addView(button("Lab",v->startActivity(new Intent(this,Lab.class))));
        bottom.addView(new Space(this),new LinearLayout.LayoutParams(0,1,1));
        send=button("Send to laptop",v->command());send.setBackground(surface(0xff5443b0));bottom.addView(send);
        LinearLayout tools=row(root);
        tools.addView(button("On phone",v->local()));
        tools.addView(button("Projects",v->project()));
        tools.addView(button("Pilot",v->pilot()));
        refresh();Peer.start(this);
    }
    void pilot(){
        Intent app=getPackageManager().getLaunchIntentForPackage("com.ultron.phone");
        if(app==null){line("Pilot","OpenUltron for Android is optional. Install it separately to use its Pilot controls.");return;}
        startActivity(app);
    }
    void local(){
        String value=entry.getText().toString().trim();
        String cmd=value.toLowerCase(Locale.ROOT);
        try {
            if(cmd.equals("battery")){
                int level=getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                line("Phone",level>=0 && level<=100?level+"%":"Battery unavailable");
            } else if(cmd.matches("timer [0-9]{1,3}( minutes?)?")){
                int min=Integer.parseInt(cmd.split(" ")[1]);
                if(min<1 || min>120){line("Phone","Use 1 to 120 minutes.");return;}
                startActivity(new Intent(android.provider.AlarmClock.ACTION_SET_TIMER)
                    .putExtra(android.provider.AlarmClock.EXTRA_LENGTH,min*60));
            } else if(cmd.equals("wifi") || cmd.equals("wi-fi")){
                startActivity(new Intent(Settings.ACTION_WIFI_SETTINGS));
            } else if(cmd.equals("bluetooth")){
                startActivity(new Intent(Settings.ACTION_BLUETOOTH_SETTINGS));
            } else if(cmd.equals("camera")){
                startActivity(new Intent(android.provider.MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA));
            } else if(cmd.equals("clock")){
                startActivity(new Intent(android.provider.AlarmClock.ACTION_SHOW_ALARMS));
            } else if(cmd.matches("volume [0-9]{1,3}%?")){
                int percent=Integer.parseInt(cmd.substring(7).replace("%",""));
                if(percent>100){line("Phone","Use a percentage from 0 to 100.");return;}
                android.media.AudioManager am=getSystemService(android.media.AudioManager.class);
                int music=android.media.AudioManager.STREAM_MUSIC;
                am.setStreamVolume(music,Math.round(percent*am.getStreamMaxVolume(music)/100f),android.media.AudioManager.FLAG_SHOW_UI);
            } else if(cmd.startsWith("note ") && value.length()<=1200){
                getSharedPreferences("local_notes",0).edit().putString("last",value.substring(5)).apply();
                line("Phone","Saved one local note. Use 'read note' or 'forget note'.");
            } else if(cmd.equals("read note")){
                line("Phone",getSharedPreferences("local_notes",0).getString("last","No local note."));
            } else if(cmd.equals("forget note")){
                getSharedPreferences("local_notes",0).edit().remove("last").apply();
                line("Phone","Note removed.");
            } else {
                line("Phone","Type or dictate battery, timer 5, clock, WiFi, Bluetooth, volume 30, camera, note …, read note or forget note. Local notes replace the previous note. Keep secrets out.");
            }
        }catch(Exception ex){line("Phone","This device could not complete the requested action.");}
    }
    void project(){
        if(Peer.base(this).isEmpty()){line("Projects","Pair with your laptop first.");return;}
        String value=entry.getText().toString().trim();
        String[] actions={"Check task counts","Save as desktop note","Add desktop task"};
        new AlertDialog.Builder(this).setTitle("JARVIS · Phone inbox").setItems(actions,(d,index)->{
            if(index!=0 && (value.isEmpty()||value.length()>1200)){line("Projects","Enter 1–1200 characters.");return;}
            Peer.io.execute(()->{
                try {
                    JSONObject body=new JSONObject().put("kind",new String[]{"counts","Note","Task"}[index]);
                    if(index!=0)body.put("text",value);
                    String msg=Peer.call(this,"inbox",body).getString("summary");
                    runOnUiThread(()->line("Projects",msg));
                }catch(Exception ex){runOnUiThread(()->line("Projects","Check your laptop inbox before retrying."));}
            });
        }).show();
    }
    public void onResume(){
        super.onResume();Peer.home=this;Peer.io.execute(()->Peer.poll(getApplicationContext()));
    }
    public void onPause(){Peer.home=null;super.onPause();}
    void scan(){
        if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.CAMERA},1);
        else startActivityForResult(new Intent(this,Scan.class),1);
    }
    public void onRequestPermissionsResult(int request,String[] permissions,int[] grants){
        super.onRequestPermissionsResult(request,permissions,grants);
        if(request==1&&grants.length>0&&grants[0]==0)scan();
    }
    protected void onActivityResult(int request,int code,Intent data){
        super.onActivityResult(request,code,data);
        if(code!=RESULT_OK||data==null)return;
        if(request==2){
            ArrayList<String> words=data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if(words!=null&&!words.isEmpty())entry.setText(words.get(0));
        }else if(request==1){
            String raw=data.getStringExtra("qr");
            try{
                String host=Peer.parse(raw);
                new AlertDialog.Builder(this).setTitle("Link to "+host+"?").setMessage("Only pair with your own laptop. This replaces its previous Android companion and shares live replies.")
                 .setNegativeButton("Cancel",null).setPositiveButton("Pair",(d,i)->Peer.io.execute(()->{
                    try{
                        Peer.pair(this,raw);
                        runOnUiThread(()->{history.setText("Linked. Try asking JARVIS to open Calculator on the laptop.");refresh();
                            if(Build.VERSION.SDK_INT>=33)requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},3);
                        });
                        Peer.poll(this);
                    }catch(Exception e){runOnUiThread(()->line("Pairing",Peer.problem(e)));}
                 })).show();
            }catch(Exception e){line("QR",Peer.problem(e));}
        }
    }
    void command(){
        String text=entry.getText().toString().trim();
        if(text.isEmpty()||text.length()>1200){line("Link","Enter 1–1200 characters.");return;}
        send.setEnabled(false);
        Peer.io.execute(()->{
            try{
                Peer.call(this,"command",new JSONObject().put("text",text));
                runOnUiThread(()->{line("YOU   ·   QUEUED",text);if(entry.getText().toString().trim().equals(text))entry.setText("");});
            }catch(Exception e){runOnUiThread(()->line("Delivery unconfirmed",Peer.problem(e)));}
            finally{runOnUiThread(()->send.setEnabled(true));}
        });
    }
    void settings(){
        LinearLayout list=new LinearLayout(this);list.setOrientation(LinearLayout.VERTICAL);list.setPadding(dp(20),0,dp(20),0);
        list.addView(label("Android notification access is optional. Android grants broad access. This app forwards only selected app names, never message text. Background polling requires the listener to be connected.",14,0xffced8fa));
        list.addView(button("Notification access",v->startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))));
        List<String> keys=new ArrayList<>(Alerts.apps.values());keys.add(0,"background");
        for(String k:keys){
            CheckBox box=new CheckBox(this);box.setText(k.equals("background")?"Check for laptop requests in background":k);
            box.setChecked(Peer.prefs(this).getBoolean(k,false));box.setOnCheckedChangeListener((v,on)->Peer.prefs(this).edit().putBoolean(k,on).apply());list.addView(box);
        }
        ScrollView container=new ScrollView(this);container.addView(list);
        new AlertDialog.Builder(this).setTitle("Phone settings").setView(container).setPositiveButton("Done",null)
          .setNegativeButton("Unpair",(d,i)->Peer.io.execute(()->{
              boolean revoked=true;
              try{Peer.call(this,"forget",new JSONObject());}catch(Exception e){revoked=false;}
              Peer.prefs(this).edit().clear().commit();
              String msg=revoked?"Disconnected.":"Removed locally. Use Disconnect Android on the laptop too.";
              runOnUiThread(()->{refresh();entry.setText("");history.setText(msg);});
          })).show();
    }
}
