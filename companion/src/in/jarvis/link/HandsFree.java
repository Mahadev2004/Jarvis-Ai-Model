package in.jarvis.link;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.*;
import android.speech.*;
import android.widget.*;
import java.util.*;

final class HandsFree implements RecognitionListener {
    final Home home;
    final Handler ui=new Handler(Looper.getMainLooper());
    SpeechRecognizer engine;
    boolean armed;
    int failures;
    static final String[] tags={"en-IN","en-US","hi-IN","pt-BR","es-ES","it-IT"};
    static String language(Home h){return h.getSharedPreferences("speech",0).getString("lang",tags[0]);}
    HandsFree(Home h){home=h;}
    void menu(){
        String[] choices={engine==null?"Listen for Hey Jarvis":"Stop listening","Language · "+language(home),"Morning brief","Messages & replies","Appearance","Navigation by label","Offline speech settings"};
        new AlertDialog.Builder(home).setTitle("Assistant").setItems(choices,(d,i)->{
            if(i==0){if(engine!=null)stop();else begin();return;}
            stop();
            if(i==1)new AlertDialog.Builder(home).setTitle("Speech recognition language").setItems(tags,(a,j)->{
                home.getSharedPreferences("speech",0).edit().putString("lang",tags[j]).apply();
                home.result.setText("Speech · "+tags[j]);
            }).show();
            if(i==2)brief();
            if(i==3)Messages.open(home);
            if(i==4)Pulse.choose(home);
            if(i==5)Navigate.choose(home);
            if(i==6)try{home.startActivity(new Intent(android.provider.Settings.ACTION_VOICE_INPUT_SETTINGS));}
                catch(Exception e){home.result.setText("Check Android voice input settings.");}
        }).show();
    }
    void brief(){
        String line=java.text.DateFormat.getDateTimeInstance().format(new Date())+" · Battery "+Device.level(home)+"% · "+
            (Peer.base(home).isEmpty()?"No laptop paired":"Laptop paired")+" · "+home.getSharedPreferences("routines",0).getAll().size()+" routines";
        home.line("Phone",line);
        new AlertDialog.Builder(home).setTitle("Morning brief").setMessage(line)
            .setNegativeButton("Close",null).setNeutralButton("Weather",(d,i)->home.executeLocal("weather"))
            .setPositiveButton("News",(d,i)->home.executeLocal("news")).show();
    }
    void begin(){
        if(home.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){
            home.requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO},83);return;
        }
        if(Build.VERSION.SDK_INT<31||!SpeechRecognizer.isOnDeviceRecognitionAvailable(home)){
            home.result.setText("On-device wake listening unavailable. Use Dictate or install a local speech service.");return;
        }
        try{
            engine=SpeechRecognizer.createOnDeviceSpeechRecognizer(home);
            engine.setRecognitionListener(this);failures=0;listen();
        }catch(Exception e){stop();home.result.setText("Could not start on-device recognition.");}
    }
    void listen(){
        if(engine==null)return;
        if(Peer.home!=home||home.getSystemService(KeyguardManager.class).isKeyguardLocked()){stop();return;}
        if(home.ai.speaking()){ui.postDelayed(this::listen,500);return;}
        home.result.setText(armed?"Listening for your command…":"Mic on · Say Hey Jarvis · Assistant to stop");
        try{engine.startListening(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
           .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
           .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true).putExtra(RecognizerIntent.EXTRA_LANGUAGE,language(home)));}
        catch(Exception e){stop();home.result.setText("Check microphone permissions and language pack.");}
    }
    void stop(){
        ui.removeCallbacksAndMessages(null);armed=false;
        SpeechRecognizer old=engine;engine=null;
        if(old!=null){old.cancel();old.destroy();home.result.setText("Wake listening stopped");}
    }
    static String command(String phrase,boolean armed){
        String raw=phrase.trim();
        if(!raw.matches("(?i)^(hey[ ,]+)?jarvis\\b.*")&&!armed)return null;
        return raw.replaceFirst("(?i)^(hey[ ,]+)?jarvis\\b[ ,.:!-]*","").replaceFirst("[.?!]+$","").trim();
    }
    public void onResults(Bundle b){
        if(engine==null)return;
        failures=0;
        ArrayList<String> words=b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        String cmd=words==null||words.isEmpty()?null:command(words.get(0),armed);
        armed=cmd!=null&&cmd.isEmpty();
        if(cmd!=null&&!cmd.isEmpty()){
            String action=cmd.toLowerCase(Locale.ROOT);
            if(action.equals("stop listening")){stop();return;}
            if(action.equals("battery")||action.equals("time")){
                home.line("Phone",action.equals("time")?java.text.DateFormat.getTimeInstance().format(new Date()):Device.level(home)+"% battery");
            }else{
                stop();home.entry.setText(cmd);
                if(action.equals("morning brief"))brief();
                else if(action.equals("read messages"))Messages.open(home);
                else if(home.getSharedPreferences("routines",0).contains(action))home.pilot();
                else home.result.setText("Review, then choose On phone, AI or Send to laptop.");
                return;
            }
        }
        ui.postDelayed(this::listen,350);
    }
    public void onError(int code){
        if(engine==null)return;
        armed=false;
        if(code!=SpeechRecognizer.ERROR_NO_MATCH&&code!=SpeechRecognizer.ERROR_SPEECH_TIMEOUT&&++failures>=3){
            stop();home.result.setText("Speech error "+code+" · check offline language pack and mic");return;}
        ui.postDelayed(this::listen,800);
    }
    public void onReadyForSpeech(Bundle b){} public void onBeginningOfSpeech(){}
    public void onEndOfSpeech(){} public void onPartialResults(Bundle b){}
    public void onRmsChanged(float f){} public void onBufferReceived(byte[] b){} public void onEvent(int n,Bundle b){}
}
