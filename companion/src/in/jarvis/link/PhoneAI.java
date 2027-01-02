package in.jarvis.link;

import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.speech.tts.TextToSpeech;
import android.speech.tts.Voice;
import android.text.InputType;
import android.util.Base64;
import android.widget.*;
import java.io.*;
import java.net.*;
import java.util.*;
import org.json.*;

final class PhoneAI {
    private final Home home;
    private String key="",model="gemini-flash-latest";
    private TextToSpeech voice;
    private boolean speak=false;
    private volatile boolean busy=false;
    private JSONArray turns=new JSONArray();
    private int generation=0;
    PairCamera camera;
    private String question;
    PhoneAI(Home h){home=h;}
    void menu(){
        String[] options={"Ask Gemini","Ask with a photo","Set session key and model",speak?"Stop spoken replies":"Read replies aloud offline","Clear session","Touch controls","Offline Gemma","Ask with both cameras","OpenRouter / NVIDIA · text"};
        new AlertDialog.Builder(home).setTitle("JARVIS on this phone")
            .setItems(options,(d,i)->{
                if(i==8){TextRoute.choose(home);return;}
                if(i==2){configure();return;}
                if(i==3){toggle();return;}
                if(i==4){clear();home.history.setText("Session cleared.");home.entry.setText("");return;}
                if(i==5){Touch.choose(home);return;}
                if(i==6){LocalBrain.open(home);return;}
                if(busy){home.line("Phone","Wait for the current reply.");return;}
                if(key.isEmpty()){configure();return;}
                question=home.entry.getText().toString().trim();
                if(question.isEmpty() || question.length()>4000){home.line("Phone","Type or dictate a question up to 4,000 characters.");return;}
                if(i==7){camera=new PairCamera(home);camera.open();return;}
                if(i==0)confirm(null,null);
                else try{home.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE),7);}
                catch(Exception e){home.line("Phone","Photo picker unavailable.");}
            }).show();
    }
    void configure(){
        LinearLayout fields=new LinearLayout(home);fields.setOrientation(LinearLayout.VERTICAL);
        EditText token=new EditText(home);token.setHint("Gemini API key");
        token.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        token.setImportantForAutofill(android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        token.setSaveEnabled(false);
        EditText id=new EditText(home);id.setText(model);id.setSingleLine(true);
        fields.addView(token);fields.addView(id);
        new AlertDialog.Builder(home).setTitle("Personal Gemini session")
            .setMessage("Enter your own key and a text model. Only held in memory. Requests use your Google quota and may incur charges.")
            .setView(fields).setNegativeButton("Cancel",null).setPositiveButton("Use",(d,i)->{
                String value=token.getText().toString().trim(),name=id.getText().toString().trim();
                token.setText("");
                if(!value.matches("[A-Za-z0-9_-]{12,256}")||!name.matches("[A-Za-z0-9._-]{2,120}")){
                    home.line("Phone","Check the key and model name.");return;}
                clear();key=value;model=name;home.line("Phone","Session ready. Choose Ask Gemini.");
            }).show();
    }
    void confirm(Uri photo,Uri second){confirm(photo,second,null);}
    void confirm(Uri photo,Uri second,String[] pair){
        if(question==null || key.isEmpty())return;
        final String q=question;
        new AlertDialog.Builder(home).setTitle("Send to Google Gemini?")
            .setMessage(q+"\n\nIncludes "+turns.length()/2+" recent text exchanges"+(pair!=null?" and both camera frames.":photo==null?".":(second==null?" and one selected photo.":" and two selected photos.")))
            .setNegativeButton("Cancel",null).setPositiveButton("Send",(d,i)->{
                if(busy)return;
                busy=true;
                int current=generation;
                String token=key,id=model;
                JSONArray memory=turns;
                home.line("You",q);home.entry.setText("");
                new Thread(()->{
                    try{
                        String reply=request(token,id,memory,q,photo,second,pair);
                        home.runOnUiThread(()->{
                            if(current!=generation||home.isDestroyed())return;
                            try{
                                if(turns.length()>=8){turns.remove(0);turns.remove(0);}
                                turns.put(turn("user",q));turns.put(turn("model",reply));
                            }catch(Exception ignored){}
                            home.line("Phone AI",reply);say(reply);
                        });
                    }catch(Exception e){
                        home.runOnUiThread(()->{if(current==generation&&!home.isDestroyed())
                            home.line("Phone","Request failed. Check the photo, connection, session key, model and quota.");});
                    }finally{busy=false;}
                }).start();
            }).show();
    }
    private JSONObject turn(String role,String text)throws Exception{
        return new JSONObject().put("role",role).put("parts",new JSONArray().put(new JSONObject().put("text",text)));
    }
    private String photoData(Uri uri)throws Exception{
        BitmapFactory.Options opt=new BitmapFactory.Options();opt.inJustDecodeBounds=true;
        try(InputStream in=home.getContentResolver().openInputStream(uri)){BitmapFactory.decodeStream(in,null,opt);}
        int side=Math.max(opt.outHeight,opt.outWidth);
        if(side<=0||side>32000)throw new IOException();
        opt.inJustDecodeBounds=false;opt.inSampleSize=1;
        while(side/opt.inSampleSize>1280)opt.inSampleSize*=2;
        try(InputStream in=home.getContentResolver().openInputStream(uri)){
            Bitmap bitmap=BitmapFactory.decodeStream(in,null,opt);
            ByteArrayOutputStream jpeg=new ByteArrayOutputStream();
            if(bitmap==null||!bitmap.compress(Bitmap.CompressFormat.JPEG,85,jpeg))throw new IOException();
            bitmap.recycle();
            return Base64.encodeToString(jpeg.toByteArray(),Base64.NO_WRAP);
        }
    }
    private String request(String token,String id,JSONArray memory,String q,Uri photo,Uri second,String[] pair)throws Exception{
        JSONObject message=turn("user",q);
        if(photo!=null)message.getJSONArray("parts").put(new JSONObject().put("inline_data",
            new JSONObject().put("mime_type","image/jpeg").put("data",photoData(photo))));
        if(second!=null)message.getJSONArray("parts").put(new JSONObject().put("inline_data",new JSONObject().put("mime_type","image/jpeg").put("data",photoData(second))));
        if(pair!=null)for(String image:pair)message.getJSONArray("parts").put(new JSONObject().put("inline_data",new JSONObject().put("mime_type","image/jpeg").put("data",image)));
        JSONObject payload=new JSONObject().put("contents",new JSONArray(memory.toString()).put(message))
            .put("generationConfig",new JSONObject().put("maxOutputTokens",2048));
        HttpURLConnection conn=(HttpURLConnection)new URL("https://generativelanguage.googleapis.com/v1beta/models/"+id+":generateContent").openConnection();
        try{
            conn.setInstanceFollowRedirects(false);conn.setConnectTimeout(12000);conn.setReadTimeout(65000);
            conn.setRequestMethod("POST");conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type","application/json");conn.setRequestProperty("x-goog-api-key",token);
            try(OutputStream out=conn.getOutputStream()){out.write(payload.toString().getBytes("UTF-8"));}
            if(conn.getResponseCode()!=200)throw new IOException();
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            try(InputStream in=conn.getInputStream()){
                byte[] buf=new byte[8192];int n;
                while((n=in.read(buf))!=-1){bytes.write(buf,0,n);if(bytes.size()>1000000)throw new IOException();}
            }
            JSONArray parts=new JSONObject(bytes.toString("UTF-8")).getJSONArray("candidates").getJSONObject(0).getJSONObject("content").getJSONArray("parts");
            StringBuilder text=new StringBuilder();
            for(int i=0;i<parts.length();i++){
                JSONObject part=parts.getJSONObject(i);
                if(!part.optBoolean("thought"))text.append(part.optString("text",""));
            }
            if(text.length()==0)throw new IOException();
            return text.toString();
        }finally{conn.disconnect();}
    }
    void toggle(){
        if(speak){speak=false;voice.stop();return;}
        if(voice!=null)voice.shutdown();
        voice=new TextToSpeech(home,status->home.runOnUiThread(()->{
            if(status==TextToSpeech.SUCCESS && voice!=null && voice.getVoices()!=null){
                for(Voice v:voice.getVoices()){
                    if(!v.isNetworkConnectionRequired()&&v.getLocale().getLanguage().equals(Locale.forLanguageTag(HandsFree.language(home)).getLanguage())&&voice.setVoice(v)==TextToSpeech.SUCCESS){
                        speak=true;home.line("Phone","Spoken replies enabled.");return;
                    }
                }
            }
            home.line("Phone","No offline voice available for this language.");
        }));
    }
    boolean speaking(){return voice!=null&&voice.isSpeaking();}
    boolean readPrivate(String text){if(!speak||voice==null)return false;say(text);return true;}
    void hush(){if(voice!=null)voice.stop();}
    void say(String text){
        if(speak&&voice!=null)voice.speak(text.substring(0,Math.min(3900,text.length())),TextToSpeech.QUEUE_FLUSH,null,"response");
    }
    void clear(){
        generation++;key="";turns=new JSONArray();question=null;speak=false;
        if(voice!=null){voice.shutdown();voice=null;}
    }
}
