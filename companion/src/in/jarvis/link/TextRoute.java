package in.jarvis.link;

import android.app.AlertDialog;
import android.text.InputType;
import android.widget.*;
import java.io.*;
import java.net.*;
import org.json.*;

/** Explicit single-turn requests only. No device permissions or laptop credentials are used. */
final class TextRoute {
    static final String[] providers={"OpenRouter","NVIDIA"};
    static final String[] endpoints={"https://openrouter.ai/api/v1/chat/completions","https://integrate.api.nvidia.com/v1/chat/completions"};
    static void choose(Home h){
        String prompt=h.entry.getText().toString().trim();
        if(prompt.isEmpty()||prompt.length()>4000){h.result.setText("Enter 1–4000 characters first.");return;}
        new AlertDialog.Builder(h).setTitle("Choose text provider").setItems(providers,(d,i)->configure(h,prompt,i)).show();
    }
    static void configure(Home h,String question,int i){
        LinearLayout fields=new LinearLayout(h);fields.setOrientation(LinearLayout.VERTICAL);
        EditText model=new EditText(h),key=new EditText(h);
        model.setHint("Model ID");model.setSingleLine(true);key.setHint("One-time API key");key.setSaveEnabled(false);
        key.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        key.setImportantForAutofill(android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        fields.addView(model);fields.addView(key);
        new AlertDialog.Builder(h).setTitle("Send to "+providers[i]+"?").setMessage(question+"\n\nThis request may incur charges. The key is not saved.")
          .setView(fields).setNegativeButton("Cancel",null).setPositiveButton("Send",(d,w)->{
            String name=model.getText().toString().trim(),token=key.getText().toString().trim();key.setText("");
            if(!name.matches("[A-Za-z0-9._:/-]{1,160}")||!token.matches("[!-~]{8,512}")){h.result.setText("Check the model and API key.");return;}
            h.result.setText("Waiting for "+providers[i]+"…");
            new Thread(()->{
                try{
                    String text=ask(i,question,name,token);
                    h.runOnUiThread(()->{if(!h.isDestroyed()){h.result.setText("Reply ready");h.line(providers[i],text);h.ai.say(text);}});
                }catch(Exception e){h.share.status("Check network, provider key, model ID and quota.");}
            }).start();
          }).show();
    }
    static String ask(int i,String prompt,String model,String token)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(endpoints[i]).openConnection();
        try{
            c.setInstanceFollowRedirects(false);c.setDoOutput(true);c.setConnectTimeout(12000);c.setReadTimeout(90000);
            c.setRequestMethod("POST");c.setRequestProperty("Content-Type","application/json");c.setRequestProperty("Authorization","Bearer "+token);
            JSONObject body=new JSONObject().put("model",model).put("stream",false).put("max_tokens",1600)
                .put("messages",new JSONArray().put(new JSONObject().put("role","user").put("content",prompt)));
            try(OutputStream out=c.getOutputStream()){out.write(body.toString().getBytes("UTF-8"));}
            if(c.getResponseCode()!=200)throw new IOException();
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            try(InputStream in=c.getInputStream()){
                byte[] buf=new byte[8192];
                for(int n;(n=in.read(buf))!=-1;){bytes.write(buf,0,n);if(bytes.size()>1000000)throw new IOException();}
            }
            return new JSONObject(bytes.toString("UTF-8")).getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content");
        }finally{c.disconnect();}
    }
}
