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
                !Routes.allowed(ip)||u.getPort()!=8001||u.getUserInfo()!=null||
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
    static final ThreadLocal<String> binding=new ThreadLocal<>();
    static JSONObject call(Context c,String op,JSONObject body)throws Exception{
        SharedPreferences p=prefs(c);
        String fingerprint=p.getString("pin","");
        String wrapped=p.getString("wrapped","");
        if(binding.get()!=null&&!binding.get().equals(wrapped))throw new IOException("Pairing changed");
        if(base(c).isEmpty())throw new IOException("Scan your laptop QR first.");
        Cipher aes=Cipher.getInstance("AES/GCM/NoPadding");
        aes.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(p.getString("iv",""),2)));
        String token=new String(aes.doFinal(Base64.decode(p.getString("wrapped",""),2)),StandardCharsets.UTF_8);
        if(!fingerprint.equals(p.getString("pin",""))||!wrapped.equals(p.getString("wrapped","")))throw new IOException("Pairing changed");
        return send(base(c),fingerprint,token,op,body);
    }
    static okhttp3.OkHttpClient tls;
    static String activePin="";
    static synchronized okhttp3.OkHttpClient socket(String pin,String ip)throws Exception{
        if((pin+ip).equals(activePin)&&tls!=null)return tls;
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
        // The desktop certificate always includes localhost. Resolve that SAN
        // to the selected route while also requiring the exact paired certificate.
        if(!Routes.allowed(ip))throw new IOException("Choose a private Wi-Fi or tailnet address.");
        InetAddress endpoint=InetAddress.getByName(ip);
        tls=new okhttp3.OkHttpClient.Builder().sslSocketFactory(ctx.getSocketFactory(),trust)
            .dns(name->Collections.singletonList(endpoint)).proxy(Proxy.NO_PROXY)
            .connectTimeout(4,TimeUnit.SECONDS).readTimeout(12,TimeUnit.SECONDS)
            .callTimeout(20,TimeUnit.SECONDS).retryOnConnectionFailure(false)
            .followRedirects(false).followSslRedirects(false).build();
        activePin=pin+ip;
        return tls;
    }
    static JSONObject send(String host,String pin,String token,String op,JSONObject body)throws Exception{
        String ip=Uri.parse(host).getHost();
        okhttp3.Request.Builder b=new okhttp3.Request.Builder().url("https://localhost:8001/api/companion/"+op)
            .post(okhttp3.RequestBody.create(body.toString(),okhttp3.MediaType.get("application/json")));
        if(!token.isEmpty())b.header("Authorization","Bearer "+token);
        okhttp3.OkHttpClient client=socket(pin,ip);
        if(op.equals("ollama"))client=client.newBuilder().readTimeout(60,TimeUnit.SECONDS).callTimeout(65,TimeUnit.SECONDS).build();
        try(okhttp3.Response reply=client.newCall(b.build()).execute()){
            int status=reply.code();
            if(status!=200)throw new IOException(status==423?"Laptop locked":status==503?"Laptop service unavailable":
                status==401?"Link expired. Scan a fresh QR.":status==403?"Access off. Check Link controls on your laptop.":
                status==409?"Transfer changed. Refresh and retry.":status==404?"Update desktop JARVIS or refresh the shared files.":"Request failed ("+status+")");
            return new JSONObject(reply.body().string());
        }
    }
    static String problem(Exception e){
        if(e instanceof SSLException)return "Certificate mismatch. Check laptop IP and scan again.";
        if(e.getClass()==IOException.class)return e.getMessage();
        return "Laptop unavailable. Check Wi-Fi and JARVIS.";
    }
    static void poll(Context c){
        Home screen=home;
        if(base(c).isEmpty()||screen==null&&(!listener||!prefs(c).getBoolean("background",false)))return;
        long start=SystemClock.elapsedRealtime();
        try{
            int level=c.getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
            JSONObject data=call(c,"poll",new JSONObject().put("battery",level).put("after",after).put("visible",screen!=null).put("session",session));
            Routes.online(c);
            String next=data.getString("session");
            if(!next.equals(session)){session=next;after=0;}
            JSONArray tasks=data.getJSONArray("tasks");
            for(int i=0;i<tasks.length();i++)Alerts.action(c,tasks.getJSONObject(i));
            if(screen==null)return;
            String state=data.optBoolean("ready")?"Connected  ·  Live":"Connected  ·  waiting for Live";
            long latency=SystemClock.elapsedRealtime()-start;
            Device.latency=latency;
            ui.post(()->{if(home==screen)screen.status.setText(state+"  ·  "+latency+" ms");});
            JSONArray replies=data.getJSONArray("replies");
            for(int i=0;i<replies.length();i++){
                JSONObject row=replies.getJSONObject(i);after=row.getLong("id");
                String text=row.getString("text");
                ui.post(()->{if(home==screen)screen.line("JARVIS",text);});
            }
        }catch(Exception e){if(e instanceof IOException)Routes.recover(c);ui.post(()->{if(screen!=null&&home==screen)screen.status.setText(problem(e));});}
    }
    private static boolean running;
    static synchronized void start(Context c){
        if(running)return;
        running=true;
        Context app=c.getApplicationContext();
        io.execute(new Runnable(){
            public void run(){
                try{poll(app);}finally{io.schedule(this,home==null?30:Device.interval(app),TimeUnit.SECONDS);}
            }
        });
    }
}
