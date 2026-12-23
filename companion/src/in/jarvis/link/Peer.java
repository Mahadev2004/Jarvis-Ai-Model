package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.security.keystore.*;
import android.util.Base64;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.*;
import java.util.concurrent.*;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.*;

final class Peer {
    static final ScheduledExecutorService io=Executors.newSingleThreadScheduledExecutor();
    static final Handler ui=new Handler(Looper.getMainLooper());
    static volatile Home home;
    static volatile boolean listener;
    static long after;
    static String session="";
    static SharedPreferences prefs(Context c){return c.getSharedPreferences("link",0);}
    static String base(Context c){return prefs(c).getString("base","");}
    static String parse(String raw)throws Exception{
        Uri u=Uri.parse(raw);
        String ip=u.getHost();
        if(!"https".equals(u.getScheme())||ip==null||!ip.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")||
                !InetAddress.getByName(ip).isSiteLocalAddress()||u.getPort()!=8001||u.getUserInfo()!=null||
                !"/auto-login".equals(u.getPath()))throw new IOException("Use Pair phone on JARVIS on the same private Wi-Fi.");
        Uri fragment=Uri.parse("https://local/?"+u.getFragment());
        String pin=fragment.getQueryParameter("pin"),proof=fragment.getQueryParameter("proof"),key=u.getQueryParameter("key");
        if(pin==null||!pin.matches("[a-f0-9]{64}")||proof==null||!proof.matches("[A-Za-z0-9_-]{32}")||key==null||key.length()!=8)
            throw new IOException("Use a new QR from the Link desktop build.");
        return "https://"+ip+":8001";
    }
    static SecretKey key()throws Exception{
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
        if(ks.containsAlias("jarvis"))return (SecretKey)ks.getKey("jarvis",null);
        KeyGenerator gen=KeyGenerator.getInstance("AES","AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder("jarvis",KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes("GCM").setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return gen.generateKey();
    }
    static void pair(Context c,String raw)throws Exception{
        String host=parse(raw);
        Uri uri=Uri.parse(raw),f=Uri.parse("https://local/?"+uri.getFragment());
        String pin=f.getQueryParameter("pin");
        JSONObject result=send(host,pin,"","pair",new JSONObject().put("key",uri.getQueryParameter("key")).put("proof",f.getQueryParameter("proof")));
        Cipher aes=Cipher.getInstance("AES/GCM/NoPadding");aes.init(Cipher.ENCRYPT_MODE,key());
        byte[] wrapped=aes.doFinal(result.getString("token").getBytes(StandardCharsets.UTF_8));
        prefs(c).edit().clear().putString("base",host).putString("pin",pin)
            .putString("iv",Base64.encodeToString(aes.getIV(),2)).putString("wrapped",Base64.encodeToString(wrapped,2)).commit();
        session="";after=0;
    }
    static JSONObject call(Context c,String op,JSONObject body)throws Exception{
        SharedPreferences p=prefs(c);
        if(base(c).isEmpty())throw new IOException("Scan your laptop QR first.");
        Cipher aes=Cipher.getInstance("AES/GCM/NoPadding");
        aes.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(p.getString("iv",""),2)));
        String token=new String(aes.doFinal(Base64.decode(p.getString("wrapped",""),2)),StandardCharsets.UTF_8);
        return send(base(c),p.getString("pin",""),token,op,body);
    }
    static SSLSocketFactory tls;
    static String activePin="";
    static SSLSocketFactory socket(String pin)throws Exception{
        if(pin.equals(activePin)&&tls!=null)return tls;
        X509TrustManager trust=new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] chain,String a)throws java.security.cert.CertificateException{throw new java.security.cert.CertificateException();}
            public void checkServerTrusted(X509Certificate[] chain,String a)throws java.security.cert.CertificateException{
                if(chain==null||chain.length==0)throw new java.security.cert.CertificateException();
                chain[0].checkValidity();
                try{
                    byte[] hash=MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded());
                    StringBuilder value=new StringBuilder();
                    for(byte b:hash)value.append(String.format(Locale.ROOT,"%02x",b&255));
                    if(!pin.contentEquals(value))throw new java.security.cert.CertificateException("Laptop certificate changed");
                }catch(NoSuchAlgorithmException e){throw new java.security.cert.CertificateException(e);}
            }
        };
        SSLContext ctx=SSLContext.getInstance("TLS");ctx.init(null,new TrustManager[]{trust},null);
        activePin=pin;tls=ctx.getSocketFactory();return tls;
    }
    static JSONObject send(String host,String pin,String token,String op,JSONObject body)throws Exception{
        HttpsURLConnection con=(HttpsURLConnection)new URL(host+"/api/companion/"+op).openConnection(Proxy.NO_PROXY);
        try{
            con.setSSLSocketFactory(socket(pin));con.setInstanceFollowRedirects(false);
            con.setConnectTimeout(4000);con.setReadTimeout(5000);con.setRequestMethod("POST");con.setDoOutput(true);
            con.setRequestProperty("Content-Type","application/json");
            if(!token.isEmpty())con.setRequestProperty("Authorization","Bearer "+token);
            byte[] data=body.toString().getBytes(StandardCharsets.UTF_8);
            con.setFixedLengthStreamingMode(data.length);
            try(OutputStream out=con.getOutputStream()){out.write(data);}
            int status=con.getResponseCode();
            if(status!=200)throw new IOException(status==423?"Laptop locked":status==503?"Gemini session unavailable":
                status==401||status==403?"Link expired. Scan a fresh QR.":"Request failed ("+status+")");
            try(BufferedReader r=new BufferedReader(new InputStreamReader(con.getInputStream(),StandardCharsets.UTF_8))){
                return new JSONObject(r.readLine());
            }
        }finally{con.disconnect();}
    }
    static String problem(Exception e){
        if(e instanceof SSLException)return "Certificate mismatch. Check laptop IP and scan again.";
        if(e.getClass()==IOException.class)return e.getMessage();
        return "Laptop unavailable. Check Wi-Fi and JARVIS.";
    }
    static void poll(Context c){
        Home screen=home;
        if(base(c).isEmpty()||screen==null&&(!listener||!prefs(c).getBoolean("background",false)))return;
        try{
            int level=c.getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
            JSONObject data=call(c,"poll",new JSONObject().put("battery",level).put("after",after).put("visible",screen!=null).put("session",session));
            String next=data.getString("session");
            if(!next.equals(session)){session=next;after=0;}
            JSONArray tasks=data.getJSONArray("tasks");
            for(int i=0;i<tasks.length();i++)Alerts.action(c,tasks.getJSONObject(i));
            if(screen==null)return;
            String state=data.optBoolean("ready")?"Connected  ·  Live":"Connected  ·  waiting for Live";
            ui.post(()->{if(home==screen)screen.status.setText(state);});
            JSONArray replies=data.getJSONArray("replies");
            for(int i=0;i<replies.length();i++){
                JSONObject row=replies.getJSONObject(i);after=row.getLong("id");
                String text=row.getString("text");
                ui.post(()->{if(home==screen)screen.line("JARVIS",text);});
            }
        }catch(Exception e){ui.post(()->{if(screen!=null&&home==screen)screen.status.setText(problem(e));});}
    }
    private static boolean running;
    static synchronized void start(Context c){
        if(running)return;
        running=true;
        Context app=c.getApplicationContext();
        io.execute(new Runnable(){
            public void run(){
                try{poll(app);}finally{io.schedule(this,home==null?15:3,TimeUnit.SECONDS);}
            }
        });
    }
}
