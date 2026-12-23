package in.jarvis.link;
import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.hardware.Camera;
import android.view.*;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.concurrent.*;

@SuppressWarnings("deprecation")
public class Scan extends Activity implements SurfaceHolder.Callback {
    Camera camera;
    volatile boolean scanning;
    final ExecutorService decoder=Executors.newSingleThreadExecutor();
    public void onCreate(Bundle state){
        super.onCreate(state);
        SurfaceView view=new SurfaceView(this);
        setContentView(view);
        view.getHolder().addCallback(this);
        TextView help=new TextView(this);
        help.setText("Centre the JARVIS QR code in the camera");
        help.setTextColor(0xffffffff);help.setBackgroundColor(0xaa000000);help.setPadding(35,70,35,36);
        addContentView(help,new ViewGroup.LayoutParams(-1,-2));
    }
    public void surfaceCreated(SurfaceHolder holder){
        try{
            camera=Camera.open();
            Camera.Parameters p=camera.getParameters();
            if(p.getSupportedFocusModes().contains("continuous-picture"))p.setFocusMode("continuous-picture");
            p.setPreviewFormat(android.graphics.ImageFormat.NV21);
            camera.setParameters(p);
            Camera.Size size=camera.getParameters().getPreviewSize();
            camera.setDisplayOrientation(90);camera.setPreviewDisplay(holder);
            camera.setPreviewCallback((bytes,source)->{
                if(scanning||bytes==null)return;
                scanning=true;
                decoder.execute(()->{
                    try{
                        int w=size.width,h=size.height;
                        LuminanceSource image=new PlanarYUVLuminanceSource(bytes,w,h,0,0,w,h,false);
                        String value=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(image))).getText();
                        runOnUiThread(()->{setResult(RESULT_OK,new Intent().putExtra("qr",value));finish();});
                    }catch(Exception ignored){scanning=false;}
                });
            });
            camera.startPreview();
        }catch(Exception ex){Toast.makeText(this,"Camera unavailable",Toast.LENGTH_LONG).show();finish();}
    }
    public void surfaceChanged(SurfaceHolder h,int f,int w,int y){}
    public void surfaceDestroyed(SurfaceHolder h){release();}
    void release(){if(camera!=null){camera.setPreviewCallback(null);camera.stopPreview();camera.release();camera=null;}}
    public void onPause(){release();super.onPause();finish();}
    protected void onDestroy(){decoder.shutdownNow();super.onDestroy();}
}
