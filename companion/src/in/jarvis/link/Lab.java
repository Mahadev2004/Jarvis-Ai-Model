package in.jarvis.link;
import android.app.Activity;
import android.os.Bundle;
import android.webkit.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
public class Lab extends Activity {
    private WebView web;
    public void onCreate(Bundle state){
        super.onCreate(state);
        web=new WebView(this);
        web.setBackgroundColor(0xff040611);
        web.setOnApplyWindowInsetsListener((v,in)->{
            v.setPadding(0,in.getSystemWindowInsetTop(),0,in.getSystemWindowInsetBottom());return in;});
        setContentView(web);
        web.getSettings().setAllowContentAccess(false);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setBlockNetworkLoads(true);
        web.getSettings().setJavaScriptEnabled(true);
        web.setWebViewClient(new WebViewClient(){
            public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest request){
                if("jarvis:close".equals(request.getUrl().toString()))finish();
                return true;
            }
        });
        try(InputStream input=getAssets().open("universe.html");ByteArrayOutputStream buf=new ByteArrayOutputStream()){
            byte[] part=new byte[4096];int n;
            while((n=input.read(part))!=-1)buf.write(part,0,n);
            String html=new String(buf.toByteArray(),StandardCharsets.UTF_8).replace("location.hash==='#phone'","true");
            web.loadDataWithBaseURL("https://lab.invalid/",html,"text/html","UTF-8",null);
        }catch(IOException e){finish();}
    }
    protected void onDestroy(){web.destroy();super.onDestroy();}
}
