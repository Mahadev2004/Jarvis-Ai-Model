package in.jarvis.link;

import android.app.AlertDialog;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.camera2.*;
import android.os.*;
import android.util.Base64;
import android.util.Size;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.io.ByteArrayOutputStream;

/** Two visible, concurrent viewfinders. Captures stay in memory. */
final class PairCamera {
    private final Home home;
    private final CameraManager manager;
    private final CameraDevice[] devices=new CameraDevice[2];
    private final TextureView[] views=new TextureView[2];
    private final Surface[] surfaces=new Surface[2];
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final String[] ids=new String[2];
    private final int[] frames=new int[2];
    private AlertDialog dialog;
    private boolean closed,started;
    PairCamera(Home h){home=h;manager=h.getSystemService(CameraManager.class);}
    void open(){
        if(Build.VERSION.SDK_INT<30){home.line("Camera","Concurrent camera discovery requires Android 11 or newer.");return;}
        if(home.checkSelfPermission(android.Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
            home.requestPermissions(new String[]{android.Manifest.permission.CAMERA},8);
            return;
        }
        try{
            for(Set<String> group:manager.getConcurrentCameraIds()){
                Arrays.fill(ids,null);
                for(String id:group){
                    Integer facing=manager.getCameraCharacteristics(id).get(CameraCharacteristics.LENS_FACING);
                    if(facing!=null && facing==CameraCharacteristics.LENS_FACING_FRONT)ids[0]=id;
                    if(facing!=null && facing==CameraCharacteristics.LENS_FACING_BACK)ids[1]=id;
                }
                if(ids[0]!=null&&ids[1]!=null)break;
            }
            if(ids[0]==null||ids[1]==null){fail();return;}
            LinearLayout layout=new LinearLayout(home);layout.setOrientation(LinearLayout.VERTICAL);
            for(int i=0;i<2;i++){
                views[i]=new TextureView(home);
                layout.addView(views[i],new LinearLayout.LayoutParams(-1,home.getResources().getDisplayMetrics().heightPixels/4));
                views[i].setSurfaceTextureListener(new TextureView.SurfaceTextureListener(){
                    public void onSurfaceTextureAvailable(SurfaceTexture s,int w,int h){begin();}
                    public void onSurfaceTextureSizeChanged(SurfaceTexture s,int w,int h){}
                    public boolean onSurfaceTextureDestroyed(SurfaceTexture s){close();return true;}
                    public void onSurfaceTextureUpdated(SurfaceTexture s){
                        for(int j=0;j<2;j++)if(views[j].getSurfaceTexture()==s)frames[j]++;
                        if(frames[0]>=3&&frames[1]>=3&&!closed)dialog.getButton(-1).setEnabled(true);
                    }
                });
            }
            dialog=new AlertDialog.Builder(home).setTitle("Front and rear cameras")
                .setView(layout).setNegativeButton("Cancel",null)
                .setPositiveButton("Capture both",(d,i)->capture()).create();
            dialog.setOnDismissListener(d->close());
            dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
            dialog.show();
            dialog.getButton(-1).setEnabled(false);
            handler.postDelayed(()->{if(!closed&&(frames[0]<3||frames[1]<3))fail();},12000);
        }catch(Exception ex){fail();}
    }
    private void begin(){
        if(closed||started||!views[0].isAvailable()||!views[1].isAvailable())return;
        started=true;
        try{
            for(int i=0;i<2;i++){
                final int idx=i;
                SurfaceTexture texture=views[i].getSurfaceTexture();
                Size[] sizes=manager.getCameraCharacteristics(ids[i]).get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP).getOutputSizes(SurfaceTexture.class);
                Size size=Arrays.stream(sizes).filter(s->s.getWidth()<=1280&&s.getHeight()<=720)
                    .max(Comparator.comparingInt(s->s.getWidth()*s.getHeight())).get();
                texture.setDefaultBufferSize(size.getWidth(),size.getHeight());
                surfaces[i]=new Surface(texture);
                manager.openCamera(ids[i],new CameraDevice.StateCallback(){
                    public void onOpened(CameraDevice camera){
                        if(closed){camera.close();return;}
                        devices[idx]=camera;
                        if(devices[0]!=null&&devices[1]!=null){preview(0);preview(1);}
                    }
                    public void onDisconnected(CameraDevice c){c.close();fail();}
                    public void onError(CameraDevice c,int e){c.close();fail();}
                },handler);
            }
        }catch(Exception e){fail();}
    }
    private void preview(int i){
        if(closed)return;
        try{
            CaptureRequest.Builder req=devices[i].createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
            req.addTarget(surfaces[i]);
            devices[i].createCaptureSession(Collections.singletonList(surfaces[i]),new CameraCaptureSession.StateCallback(){
                public void onConfigured(CameraCaptureSession session){
                    if(closed){session.close();return;}
                    try{session.setRepeatingRequest(req.build(),null,handler);}catch(Exception ex){fail();}
                }
                public void onConfigureFailed(CameraCaptureSession session){fail();}
            },handler);
        }catch(Exception ex){fail();}
    }
    private void capture(){
        if(closed)return;
        try{
            String[] pair=new String[2];
            for(int i=0;i<2;i++){
                Bitmap frame=views[i].getBitmap();
                ByteArrayOutputStream buffer=new ByteArrayOutputStream();
                if(frame==null||!frame.compress(Bitmap.CompressFormat.JPEG,83,buffer))throw new IllegalStateException();
                frame.recycle();
                pair[i]=Base64.encodeToString(buffer.toByteArray(),Base64.NO_WRAP);
            }
            close();
            home.ai.confirm(null,null,pair);
        }catch(Exception ex){home.line("Camera","Could not capture both frames.");close();}
    }
    void close(){
        if(closed)return;
        closed=true;
        for(CameraDevice d:devices)if(d!=null)d.close();
        for(Surface s:surfaces)if(s!=null)s.release();
        if(dialog!=null)dialog.dismiss();
    }
    private void fail(){
        if(!closed)home.line("Camera","This configuration could not open both cameras. Select two photos instead.");
        close();
    }
}
