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
    Pulse pulse;
    final HandsFree hands=new HandsFree(this);
    void dictate(int request){
        hands.stop();
        try{startActivityForResult(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE,HandsFree.language(this))
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true),request);}
        catch(Exception e){line("Voice","No Android speech recogniser available.");}
    }
    Automation automation;
    final PhoneAI ai=new PhoneAI(this);
    TextView status,history,result;
    Share share;
    Controls controls;
    Button pair,options,send;
    EditText entry;
    ScrollView scroll;
    int dp(int x){return (int)(getResources().getDisplayMetrics().density*x);}
    TextView label(String s,int size,int color){
        TextView v=new TextView(this);v.setText(s);v.setTextColor(color);v.setTextSize(size);v.setPadding(0,dp(8),0,dp(8));return v;
    }
    GradientDrawable surface(int color){
        GradientDrawable g=new GradientDrawable();g.setCornerRadius(dp(22));g.setColor(color);g.setStroke(dp(1),0x407ee9ff);return g;
    }
    Button button(String title,View.OnClickListener action){
        Button b=new Button(this);b.setAllCaps(false);b.setText(title);b.setTextSize(14);b.setMinWidth(0);
        b.setTextColor(0xffdcf4ff);b.setBackground(surface(0xff1e2542));b.setPadding(dp(15),dp(9),dp(15),dp(9));b.setOnClickListener(action);return b;
    }
    LinearLayout row(LinearLayout parent){
        LinearLayout row=new LinearLayout(this);row.setGravity(Gravity.CENTER_VERTICAL);row.setPadding(0,dp(6),0,dp(6));parent.addView(row,new LinearLayout.LayoutParams(-1,-2));return row;
    }
    void line(String name,String s){
        if(name.equals("JARVIS")||name.equals("Phone"))ai.say(s);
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
        automation=new Automation(this);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackground(new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff153449,0xff070a16,0xff201a3f}));
        root.setOnApplyWindowInsetsListener((v,in)->{
            int bottom=in.getSystemWindowInsetBottom();
            if(Build.VERSION.SDK_INT>=30)bottom=in.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()).bottom;
            v.setPadding(dp(18),dp(16)+in.getSystemWindowInsetTop(),dp(18),dp(12)+bottom);return in;
        });
        setContentView(root);
        pulse=new Pulse(this);root.addView(pulse,new LinearLayout.LayoutParams(-1,dp(44)));
        status=label("",14,0xff80dfed);root.addView(status);
        LinearLayout top=row(root);
        pair=button("",v->scan());
        top.addView(pair);top.addView(new Space(this),new LinearLayout.LayoutParams(0,1,1));
        options=button("Phone settings",v->settings());top.addView(options);
        result=label("Adaptive preview  ·  "+Device.width(this)+" px",13,0xffa3d5ed);
        result.setMaxLines(2);root.addView(result);
        share=new Share(this,result);controls=new Controls(this);
        HorizontalScrollView bar=new HorizontalScrollView(this);
        LinearLayout shortcuts=new LinearLayout(this);bar.addView(shortcuts);root.addView(bar);
        shortcuts.addView(button("Devices",v->controls.open()));
        shortcuts.addView(button("Share",v->share.menu()));
        shortcuts.addView(button("Vision & mic",v->controls.vision()));
        shortcuts.addView(button("Remote",v->controls.media()));
        scroll=new ScrollView(this);
        history=label("Open Pair phone on your laptop and scan its QR here. Both devices must be on the same private network.\n\nCommands go to the running desktop assistant. Review dictated text before sending.",16,0xffc9d4eb);
        history.setLineSpacing(dp(3),1);scroll.addView(history);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        entry=new EditText(this);entry.setBackground(surface(0xff11182b));entry.setHint("Ask your laptop…");entry.setMaxLines(4);entry.setTextSize(17);entry.setPadding(dp(16),dp(14),dp(16),dp(14));root.addView(entry);
        LinearLayout bottom=row(root);
        Button dictate=button("Dictate",v->dictate(2));bottom.addView(dictate);
        bottom.addView(button("Lab",v->startActivity(new Intent(this,Lab.class))));
        bottom.addView(new Space(this),new LinearLayout.LayoutParams(0,1,1));
        send=button("Send to laptop",v->command());send.setBackground(surface(0xff5443b0));bottom.addView(send);
        HorizontalScrollView strip=new HorizontalScrollView(this);
        root.addView(strip);
        LinearLayout tools=new LinearLayout(this);
        strip.addView(tools);
        tools.addView(button("Assistant",v->hands.menu()));
        tools.addView(button("Auto",v->automation.menu()));
        tools.addView(button("Stop",v->automation.stop(true)));
        tools.addView(button("AI",v->ai.menu()));
        tools.addView(button("On phone",v->local()));
        tools.addView(button("Projects",v->project()));
        tools.addView(button("Pilot",v->pilot()));
        refresh();Peer.start(this);
        if(state==null)root.post(()->{
            share.receiveIntent();
            String action=getIntent().getAction();
            if("in.jarvis.link.voice".equals(action))dictate.performClick();
            if("in.jarvis.link.share".equals(action))share.menu();
            if("in.jarvis.link.vision".equals(action))controls.vision();
            if("in.jarvis.link.media".equals(action))controls.media();
            Updates.check(this,false);
        });
    }
    String pendingTorch;
    void torch(String cmd)throws Exception{
        if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
            pendingTorch=cmd;
            requestPermissions(new String[]{Manifest.permission.CAMERA},4);
            return;
        }
        android.hardware.camera2.CameraManager cm=getSystemService(android.hardware.camera2.CameraManager.class);
        for(String id:cm.getCameraIdList()){
            android.hardware.camera2.CameraCharacteristics info=cm.getCameraCharacteristics(id);
            if(Boolean.TRUE.equals(info.get(android.hardware.camera2.CameraCharacteristics.FLASH_INFO_AVAILABLE))){
                cm.setTorchMode(id,cmd.endsWith("on"));
                return;
            }
        }
        line("Phone","No flashlight available.");
    }
    void pilot(){
        String value=entry.getText().toString().trim();
        SharedPreferences routines=getSharedPreferences("routines",0);
        if(!value.isEmpty())value=routines.getString(value.toLowerCase(Locale.ROOT),value);
        if(value.isEmpty()){
            ArrayList<String> options=new ArrayList<>(routines.getAll().keySet());
            Collections.sort(options);
            int saved=options.size();
            Collections.addAll(options,"battery then volume 30 then timer 25","clock","wifi","bluetooth","camera","play pause");
            new AlertDialog.Builder(this).setTitle("Choose a routine to review")
                .setItems(options.toArray(new String[0]),(d,i)->{
                    entry.setText(i<saved?routines.getString(options.get(i),""):options.get(i));
                    pilot();
                }).show();
            return;
        }
        final String sequence=value;
        String[] steps=sequence.split("(?i) +then +",-1);
        if(steps.length>8){line("Pilot","Use up to eight steps.");return;}
        for(int i=0;i<steps.length;i++){
            String c=steps[i].trim().toLowerCase(Locale.ROOT);
            boolean inline=c.matches("wait ([1-9]|[12][0-9]|30)|battery|flashlight (on|off)|volume ([0-9]{1,2}|100)%?|play pause|next track|previous track|read note");
            boolean launch=c.matches("search .+|news|weather( .+)?|dial [+0-9 ]+|camera|wi-?fi|bluetooth|clock|timer ([1-9]|[1-9][0-9]|1[01][0-9]|120)( minutes?)?|open .+|alarm ([01]?[0-9]|2[0-3]):[0-5][0-9]");
            if(!inline && !(launch && i==steps.length-1)){
                line("Pilot","Try battery then volume 30 then open Maps. End with at most one app, camera, clock, WiFi, Bluetooth, alarm 07:30 or timer 5. Media controls include play pause, next track and previous track.");
                return;
            }
        }
        new AlertDialog.Builder(this).setTitle("Run on this phone?").setMessage(String.join("\n",steps))
            .setPositiveButton("Run",(d,i)->{
                automation.runSteps(steps);
            }).setNegativeButton("Cancel",null)
            .setNeutralButton(routines.getAll().containsValue(sequence)?"Forget":"Save routine",(d,i)->{
                if(routines.getAll().containsValue(sequence)){
                    for(String name:routines.getAll().keySet())
                        if(sequence.equals(routines.getString(name,"")))routines.edit().remove(name).apply();
                }
                else {
                    EditText name=new EditText(this);name.setHint("e.g. movie time");
                    new AlertDialog.Builder(this).setTitle("Routine name").setView(name)
                        .setNegativeButton("Cancel",null).setPositiveButton("Save",(a,b)->{
                            String title=name.getText().toString().trim().toLowerCase(Locale.ROOT);
                            if(title.isEmpty()||title.length()>48||routines.contains(title)){
                                line("Pilot","Choose a new name up to 48 characters.");return;}
                            routines.edit().putString(title,sequence).apply();
                            line("Pilot","Dictate "+title+" and tap Pilot to review.");
                        }).show();
                }
                line("Pilot","Clear the input and tap Pilot for your routines.");
            }).show();
    }
    void local(){
        executeLocal(entry.getText().toString().trim());
    }
    boolean executeLocal(String value){
        String cmd=value.toLowerCase(Locale.ROOT);
        try {
            if(cmd.matches("flashlight (on|off)")){
                torch(cmd);
            } else if(cmd.matches("dial [+0-9 ]{3,22}")){
                startActivity(new Intent(Intent.ACTION_DIAL,android.net.Uri.fromParts("tel",value.substring(5),null)));
            } else if(cmd.matches("news|weather( .+)?|search .+")){
                String query=cmd.startsWith("search ")?value.substring(7):value;
                startActivity(new Intent(Intent.ACTION_VIEW,android.net.Uri.parse("https://www.google.com/search?q="+android.net.Uri.encode(query))));
            } else if(cmd.matches("remind [1-9][0-9]{0,2} .+")){
                String[] words=value.split(" ",3);
                startActivity(new Intent(android.provider.AlarmClock.ACTION_SET_TIMER)
                    .putExtra(android.provider.AlarmClock.EXTRA_LENGTH,60*Integer.parseInt(words[1]))
                    .putExtra(android.provider.AlarmClock.EXTRA_MESSAGE,words[2]));
            } else if(cmd.startsWith("open ")){
                PackageManager pm=getPackageManager();
                Intent apps=new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
                ArrayList<android.content.pm.ResolveInfo> found=new ArrayList<>();
                for(android.content.pm.ResolveInfo r:pm.queryIntentActivities(apps,0))
                    if(r.loadLabel(pm).toString().equalsIgnoreCase(value.substring(5)))found.add(r);
                if(found.size()!=1){line("Pilot","Use the exact name of one installed launcher app.");return false;}
                android.content.pm.ActivityInfo a=found.get(0).activityInfo;
                startActivity(apps.setClassName(a.packageName,a.name));
            } else if(cmd.matches("alarm ([01]?[0-9]|2[0-3]):[0-5][0-9]")){
                String[] parts=cmd.substring(6).split(":");
                startActivity(new Intent(android.provider.AlarmClock.ACTION_SET_ALARM)
                    .putExtra(android.provider.AlarmClock.EXTRA_HOUR,Integer.parseInt(parts[0]))
                    .putExtra(android.provider.AlarmClock.EXTRA_MINUTES,Integer.parseInt(parts[1])));
            } else if(cmd.matches("play pause|next track|previous track")){
                int key=cmd.equals("play pause")?KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE:
                    cmd.equals("next track")?KeyEvent.KEYCODE_MEDIA_NEXT:KeyEvent.KEYCODE_MEDIA_PREVIOUS;
                android.media.AudioManager am=getSystemService(android.media.AudioManager.class);
                am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN,key));
                am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_UP,key));
            } else if(cmd.equals("battery")){
                int level=getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                line("Phone",level>=0 && level<=100?level+"%":"Battery unavailable");
            } else if(cmd.matches("timer [0-9]{1,3}( minutes?)?")){
                int min=Integer.parseInt(cmd.split(" ")[1]);
                if(min<1 || min>120){line("Phone","Use 1 to 120 minutes.");return false;}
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
                if(percent>100){line("Phone","Use a percentage from 0 to 100.");return false;}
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
                line("Phone","Type or dictate flashlight on, weather, news, search …, dial …, remind 20 stretch, open Maps, alarm 07:30, play pause, battery, timer 5, clock, WiFi, Bluetooth, volume 30, camera, note …, read note or forget note. Local notes replace the previous note. Keep secrets out.");
            }
            return true;
        }catch(Exception ex){line("Phone","This device could not complete the requested action.");return false;}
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
        super.onResume();Touch.returning();Peer.home=this;Peer.io.execute(()->Peer.poll(getApplicationContext()));
    }
    public void onDestroy(){ai.clear();super.onDestroy();}
    public void onPause(){hands.stop();ai.hush();automation.stop(false);if(ai.camera!=null)ai.camera.close();Peer.home=null;super.onPause();}
    void scan(){
        if(share.busy){share.status("Pause transfers before pairing.");return;}share.last=null;
        if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.CAMERA},1);
        else startActivityForResult(new Intent(this,Scan.class),1);
    }
    public void onRequestPermissionsResult(int request,String[] permissions,int[] grants){
        super.onRequestPermissionsResult(request,permissions,grants);
        if(request==83&&grants.length>0&&grants[0]==0)hands.begin();
        if(request==8&&grants.length>0&&grants[0]==0){ai.camera=new PairCamera(this);ai.camera.open();}
        if(request==4&&grants.length>0&&grants[0]==0&&pendingTorch!=null){
            executeLocal(pendingTorch);pendingTorch=null;
        }
        if(request==1&&grants.length>0&&grants[0]==0)scan();
    }
    protected void onActivityResult(int request,int code,Intent data){
        super.onActivityResult(request,code,data);
        if(code!=RESULT_OK||data==null)return;
        if(request>=31&&request<=33){share.result(request,data);return;}
        if(request==36){controls.ocr(data.getData());return;}
        if(request==84){
            ArrayList<String> words=data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if(words!=null&&!words.isEmpty())Messages.compose(this,Messages.selected,words.get(0));
            return;
        }
        if(request==7){ClipData clips=data.getClipData(); if(clips==null)ai.confirm(data.getData(),null);else if(clips.getItemCount()==2)ai.confirm(clips.getItemAt(0).getUri(),clips.getItemAt(1).getUri());else line("Phone","Select one or two photos.");return;}
        if(request==2||request==12){
            ArrayList<String> words=data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if(words!=null&&!words.isEmpty()){entry.setText(words.get(0));if(request==12)pilot();}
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
        switch(text.toLowerCase(Locale.ROOT).replaceFirst("^jarvis[, ]+","")){
            case "share files":case "send files":share.menu();return;
            case "show laptop camera":case "view laptop webcam":case "use phone camera":case "share screen":case "use phone mic":controls.vision();return;
            case "open phone link":case "open mobile devices":case "open windows camera":case "open camera settings":case "open clipboard settings":
                String shortcut=text.toLowerCase(Locale.ROOT).replaceFirst("^jarvis[, ]+","").substring(5).replace(' ','_');
                Peer.io.execute(()->{try{share.status(Peer.call(this,"shortcut",new JSONObject().put("action",shortcut)).getString("result"));}
                    catch(Exception e){share.status(Peer.problem(e));}});return;
            case "media controls":controls.media();return;
        }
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
        list.addView(label("Android notification access is optional. Android grants broad access. Assistant → Messages can read enabled alerts locally and offer a reviewed reply. This app forwards only selected app names, never message text. Background polling requires the listener to be connected.",14,0xffced8fa));
        list.addView(button("Notification access",v->startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))));
        List<String> keys=new ArrayList<>(Alerts.apps.values());keys.add(0,"background");
        for(String k:keys){
            CheckBox box=new CheckBox(this);box.setText(k.equals("background")?"Check for laptop requests in background":k);
            box.setChecked(Peer.prefs(this).getBoolean(k,false));box.setOnCheckedChangeListener((v,on)->Peer.prefs(this).edit().putBoolean(k,on).apply());list.addView(box);
        }
        ScrollView container=new ScrollView(this);container.addView(list);
        new AlertDialog.Builder(this).setTitle("Phone settings").setView(container).setPositiveButton("Done",null)
          .setNegativeButton("Unpair",(d,i)->Peer.io.execute(()->{
              if(share.busy){share.status("Pause transfers before unpairing.");return;}share.last=null;
              boolean revoked=true;
              try{Peer.call(this,"forget",new JSONObject());}catch(Exception e){revoked=false;}
              Peer.prefs(this).edit().clear().commit();
              String msg=revoked?"Disconnected.":"Removed locally. Use Disconnect Android on the laptop too.";
              runOnUiThread(()->{refresh();entry.setText("");history.setText(msg);});
          })).show();
    }
}
