package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.net.Uri;
import android.content.pm.*;
import android.os.*;
import java.io.*;
import java.net.*;
import java.util.*;
import org.json.*;

final class Updates {
    static final String API="https://api.github.com/repos/Mahadev2004/Jarvis-Ai-Model/releases/latest";
    static String read(HttpURLConnection c)throws Exception{
        StringBuilder b=new StringBuilder();
        try(BufferedReader r=new BufferedReader(new InputStreamReader(c.getInputStream()))){
            for(String line;(line=r.readLine())!=null;){if(b.length()>500000)throw new IOException();b.append(line);}
        }return b.toString();
    }
    static void check(Home h,boolean manual){
        if(!manual&&System.currentTimeMillis()-Peer.prefs(h).getLong("checked",0)<86400000L)return;
        if(manual)h.result.setText("Checking signed releases…");
        new Thread(()->{
            try{
                HttpURLConnection c=(HttpURLConnection)new URL(API).openConnection();
                c.setConnectTimeout(5000);c.setReadTimeout(7000);
                if(c.getResponseCode()!=200)throw new IOException();
                JSONObject release=new JSONObject(read(c));
                JSONArray list=release.getJSONArray("assets");
                long installed=h.getPackageManager().getPackageInfo(h.getPackageName(),0).getLongVersionCode();
                JSONObject found=null;
                for(int i=0;i<list.length();i++){
                    JSONObject a=list.getJSONObject(i);String name=a.getString("name");
                    if(name.matches("JARVIS-Link-[0-9]{1,8}\\.apk")&&Long.parseLong(name.substring(12,name.length()-4))>installed)found=a;
                }
                Peer.prefs(h).edit().putLong("checked",System.currentTimeMillis()).apply();
                if(found==null){if(manual)h.share.status("No newer Android release listed. Use Devices → Connection test for diagnostics.");return;}
                String url=found.getString("browser_download_url"),notes=release.optString("body","");
                if(!url.startsWith("https://github.com/Mahadev2004/Jarvis-Ai-Model/releases/download/"))throw new IOException();
                h.runOnUiThread(()->{if(!h.isFinishing()&&!h.isDestroyed()&&Peer.home==h)new AlertDialog.Builder(h)
                    .setTitle("Android update available").setMessage(notes.substring(0,Math.min(600,notes.length())))
                    .setNegativeButton("Later",null).setPositiveButton("Download & verify",(d,i)->install(h,url,installed)).show();});
            }catch(Exception e){if(manual)h.share.status("No release feed reachable. Check network or use a signed build from the repo.");}
        }).start();
    }
    static void install(Home h,String url,long installed){
        new Thread(()->{
            File tmp=null;
            try{
                tmp=File.createTempFile("upgrade",".apk",h.getCacheDir());
                URLConnection c=new URL(url).openConnection();c.setConnectTimeout(8000);c.setReadTimeout(20000);
                try(InputStream in=c.getInputStream();FileOutputStream out=new FileOutputStream(tmp)){
                    byte[] buf=new byte[65536];long total=0;
                    for(int n;(n=in.read(buf))!=-1;){if((total+=n)>180000000)throw new IOException();out.write(buf,0,n);}
                }
                PackageManager pm=h.getPackageManager();
                PackageInfo old=pm.getPackageInfo(h.getPackageName(),PackageManager.GET_SIGNING_CERTIFICATES);
                PackageInfo apk=pm.getPackageArchiveInfo(tmp.getAbsolutePath(),PackageManager.GET_SIGNING_CERTIFICATES);
                if(apk==null||!old.packageName.equals(apk.packageName)||apk.getLongVersionCode()<=installed||
                  !Arrays.equals(old.signingInfo.getApkContentsSigners(),apk.signingInfo.getApkContentsSigners()))throw new IOException();
                if(!pm.canRequestPackageInstalls()){
                    h.runOnUiThread(()->h.startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+h.getPackageName()))));
                    h.share.status("Allow installs for Link if trusted, then check again.");return;
                }
                PackageInstaller pi=pm.getPackageInstaller();int id=pi.createSession(new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL));
                try(PackageInstaller.Session session=pi.openSession(id)){
                    try(InputStream in=new FileInputStream(tmp);OutputStream out=session.openWrite("base.apk",0,tmp.length())){
                        byte[] buf=new byte[65536];for(int n;(n=in.read(buf))!=-1;)out.write(buf,0,n);session.fsync(out);
                    }
                    PendingIntent result=PendingIntent.getBroadcast(h,id,new Intent(h,UpdateResult.class),Build.VERSION.SDK_INT>=31?PendingIntent.FLAG_MUTABLE:0);
                    session.commit(result.getIntentSender());
                }
            }catch(Exception e){h.share.status("Update blocked. Check the signing key, available space and internet connection.");}
            finally{if(tmp!=null)tmp.delete();}
        }).start();
    }
}
