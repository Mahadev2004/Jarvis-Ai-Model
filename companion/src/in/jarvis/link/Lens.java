package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.Camera;
import android.media.*;
import android.media.projection.MediaProjectionManager;
import android.os.*;
import android.util.Base64;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

@SuppressWarnings("deprecation")
public class Lens extends Activity {
    final ExecutorService io=Executors.newSingleThreadExecutor();
    volatile boolean live=true;
    String mode;
    String paired;
    ImageView frame;
    TextureView texture;
    TextView status;
    Camera camera;
    AudioRecord mic;
    boolean front;
    int rotation;
    LinearLayout controls;
    final AtomicBoolean sending=new AtomicBoolean();
    long last;
    Button button(String title,View.OnClickListener click){
        Button b=new Button(this);b.setAllCaps(false);b.setText(title);b.setOnClickListener(click);return b;
    }
    public void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON|WindowManager.LayoutParams.FLAG_SECURE);
        paired=Peer.prefs(this).getString("wrapped","");
        mode=getIntent().getStringExtra("mode");
        if(mode==null){finish();return;}
        LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setBackgroundColor(0xff0b1024);
        layout.setOnApplyWindowInsetsListener((v,i)->{v.setPadding(22,22+i.getSystemWindowInsetTop(),22,22+i.getSystemWindowInsetBottom());return i;});
        status=new TextView(this);status.setTextColor(0xff99edec);status.setTextSize(17);
        status.setText("JARVIS   /   "+mode+" · starting…");layout.addView(status);
        frame=new ImageView(this);frame.setAdjustViewBounds(true);
        texture=new TextureView(this);
        layout.addView(mode.equals("camera")?texture:frame,new LinearLayout.LayoutParams(-1,0,1));
        HorizontalScrollView strip=new HorizontalScrollView(this);controls=new LinearLayout(this);strip.addView(controls);layout.addView(strip);
        controls.addView(button("Stop",v->finish()));
        setContentView(layout);
        io.execute(()->Peer.binding.set(paired));
        input.execute(()->Peer.binding.set(paired));
        if(mode.equals("desktop")||mode.equals("webcam")){
            if(getPackageManager().hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE))
                controls.addView(button("Float",v->{try{enterPictureInPictureMode(new PictureInPictureParams.Builder().build());}catch(Exception ignored){}}));
            if(mode.equals("desktop"))pad();
            io.execute(this::view);
        }else if(mode.equals("listen")){
            io.execute(this::listen);
        }else if(mode.equals("screen")){
            startActivityForResult(getSystemService(MediaProjectionManager.class).createScreenCaptureIntent(),6);
        }else{
            String permission=mode.equals("camera")?android.Manifest.permission.CAMERA:android.Manifest.permission.RECORD_AUDIO;
            if(checkSelfPermission(permission)!=PackageManager.PERMISSION_GRANTED)requestPermissions(new String[]{permission},5);
            else begin();
        }
    }
    protected void onActivityResult(int req,int result,Intent intent){
        super.onActivityResult(req,result,intent);
        if(req==6&&result==RESULT_OK&&intent!=null){
            startForegroundService(new Intent(this,Projection.class).putExtra("grant",intent));
        }
        finish();
    }
    public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(results.length>0&&results[0]==0)begin();else finish();
    }
    void begin(){
        if(!live)return;
        if(mode.equals("mic")){io.execute(this::audio);return;}
        controls.addView(button("Flip",v->{releaseCamera();front=!front;open();}));
        texture.setSurfaceTextureListener(new TextureView.SurfaceTextureListener(){
            public void onSurfaceTextureAvailable(SurfaceTexture t,int w,int h){open();}
            public void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h){}
            public void onSurfaceTextureUpdated(SurfaceTexture t){}
            public boolean onSurfaceTextureDestroyed(SurfaceTexture t){releaseCamera();return true;}
        });
        if(texture.isAvailable())open();
    }
    void open(){
        try{
            Camera.CameraInfo info=new Camera.CameraInfo();int id=0;
            for(;id<Camera.getNumberOfCameras();id++){
                Camera.getCameraInfo(id,info);
                if((info.facing==Camera.CameraInfo.CAMERA_FACING_FRONT)==front)break;
            }
            if(id==Camera.getNumberOfCameras()){status.setText("No matching lens. Try Flip.");return;}
            camera=Camera.open(id);
            Camera.Parameters p=camera.getParameters();
            int goal=Device.width(this);
            Camera.Size best=null;
            for(Camera.Size s:p.getSupportedPreviewSizes())
                if(best==null||Math.abs(s.width-goal)<Math.abs(best.width-goal))best=s;
            p.setPreviewSize(best.width,best.height);p.setPreviewFormat(ImageFormat.NV21);
            camera.setParameters(p);
            int r=getWindowManager().getDefaultDisplay().getRotation()*90;
            rotation=front?(info.orientation+r)%360:(info.orientation-r+360)%360;
            camera.setDisplayOrientation(front?(360-rotation)%360:rotation);
            camera.setPreviewTexture(texture.getSurfaceTexture());
            camera.setPreviewCallback((raw,c)->{
                long now=SystemClock.elapsedRealtime();
                if(!live||raw==null||now-last<110||!sending.compareAndSet(false,true))return;
                last=now;
                Camera.Size s=c.getParameters().getPreviewSize();
                io.execute(()->{
                    try{
                        ByteArrayOutputStream out=new ByteArrayOutputStream();
                        new YuvImage(raw,ImageFormat.NV21,s.width,s.height,null).compressToJpeg(new Rect(0,0,s.width,s.height),65,out);
                        byte[] bytes=out.toByteArray();
                        Bitmap b=BitmapFactory.decodeByteArray(bytes,0,bytes.length);
                        Matrix m=new Matrix();m.postRotate(rotation);
                        Bitmap upright=Bitmap.createBitmap(b,0,0,b.getWidth(),b.getHeight(),m,true);
                        if(live)stream(this,mode,jpeg(upright,Device.width(this)));
                        upright.recycle();if(b!=upright)b.recycle();
                        note("Camera live · "+s.width+" × "+s.height);
                    }catch(Exception e){fail(e);}finally{sending.set(false);}
                });
            });
            camera.startPreview();
        }catch(Exception e){fail(e);}
    }
    static byte[] jpeg(Bitmap b,int width){
        float scale=Math.min(1f,width/(float)Math.max(b.getWidth(),b.getHeight()));
        Bitmap small=Bitmap.createScaledBitmap(b,Math.max(1,Math.round(b.getWidth()*scale)),Math.max(1,Math.round(b.getHeight()*scale)),true);
        ByteArrayOutputStream out=new ByteArrayOutputStream();small.compress(Bitmap.CompressFormat.JPEG,65,out);
        if(small!=b)small.recycle();return out.toByteArray();
    }
    static void stream(Context c,String kind,byte[] bytes)throws Exception{
        Peer.call(c,"stream",new JSONObject().put("kind",kind).put("data",Base64.encodeToString(bytes,Base64.NO_WRAP)));
    }
    void audio(){
        AudioRecord recorder=null;
        try{
            int min=AudioRecord.getMinBufferSize(16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT);
            recorder=new AudioRecord(MediaRecorder.AudioSource.MIC,16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT,Math.max(min,32000));
            mic=recorder;
            recorder.startRecording();
            byte[] pcm=new byte[6400];
            while(live){
                int n=recorder.read(pcm,0,pcm.length);
                if(n<=0)throw new IOException("Microphone unavailable");
                if(live)stream(this,"mic",java.util.Arrays.copyOf(pcm,n));
                note("Microphone live · 16 kHz\nKeep Link visible. Tap Stop to disconnect.");
            }
        }catch(Exception e){fail(e);}finally{if(recorder!=null)recorder.release();mic=null;}
    }
    void listen(){
        AudioTrack out=null;
        try{
            int min=AudioTrack.getMinBufferSize(16000,AudioFormat.CHANNEL_OUT_MONO,AudioFormat.ENCODING_PCM_16BIT);
            out=new AudioTrack(AudioManager.STREAM_MUSIC,16000,AudioFormat.CHANNEL_OUT_MONO,AudioFormat.ENCODING_PCM_16BIT,Math.max(min,16000),AudioTrack.MODE_STREAM);
            out.play();
            note("Listening to shared laptop mic · use headphones");
            while(live){
                String b=Peer.call(this,"listen",new JSONObject()).getString("data");
                if(b.isEmpty()){Thread.sleep(65);continue;}
                byte[] raw=Base64.decode(b,2);
                if(live&&out.write(raw,0,raw.length)<0)throw new IOException("Playback unavailable");
            }
        }catch(Exception e){fail(e);}finally{if(out!=null)out.release();}
    }
    void view(){
        try{
            if(mode.equals("webcam")&&!Peer.call(this,"webcam_request",new JSONObject()).optBoolean("enabled")){
                note("Waiting for laptop approval · F8 → Link controls → Share webcam");
                for(int i=0;i<22&&live;i++){
                    Thread.sleep(2000);
                    if(Peer.call(this,"health",new JSONObject()).getJSONArray("enabled").toString().contains("\"webcam\""))break;
                }
            }
            while(live){
                String data=Peer.call(this,"display",new JSONObject().put("kind",mode)).getString("data");
                if(!data.isEmpty()){
                    byte[] raw=Base64.decode(data,2);Bitmap b=BitmapFactory.decodeByteArray(raw,0,raw.length);
                    runOnUiThread(()->{if(live)frame.setImageBitmap(b);});
                    note(mode+" · live");
                }else{
                    runOnUiThread(()->frame.setImageDrawable(null));note("Waiting for laptop preview");
                }
                Thread.sleep(Device.tier(this)==0?380:130);
            }
        }catch(Exception e){fail(e);}
    }
    final ExecutorService input=Executors.newSingleThreadExecutor();
    void send(String kind,int x,int y,String text){
        input.execute(()->{if(!live)return;try{
            Peer.call(this,"input",new JSONObject().put("kind",kind).put("x",x).put("y",y).put("text",text));
        }catch(Exception e){note(Peer.problem(e));}});
    }
    void pad(){
        controls.addView(button("Click",v->send("tap",0,0,"")));
        controls.addView(button("Type",v->{
            EditText entry=new EditText(this);entry.setSingleLine(true);
            new AlertDialog.Builder(this).setTitle("Type on the laptop").setView(entry)
                .setPositiveButton("Type",(d,i)->send("text",0,0,entry.getText().toString())).setNegativeButton("Cancel",null).show();
        }));
        for(String kind:new String[]{"backspace","enter"})controls.addView(button(kind,v->send(kind,0,0,"")));
        controls.addView(button("↑",v->send("scroll",0,1,"")));
        controls.addView(button("↓",v->send("scroll",0,-1,"")));
        frame.setOnTouchListener(new View.OnTouchListener(){
            float x,y;long last;
            public boolean onTouch(View v,MotionEvent e){
                if(e.getAction()==MotionEvent.ACTION_MOVE&&e.getEventTime()-last>70){
                    send("move",Math.round(e.getX()-x),Math.round(e.getY()-y),"");last=e.getEventTime();
                }else if(e.getAction()!=MotionEvent.ACTION_DOWN)return true;
                x=e.getX();y=e.getY();return true;
            }
        });
    }
    void note(String s){runOnUiThread(()->{if(live)status.setText(s);});}
    void fail(Exception e){runOnUiThread(()->{if(live){Toast.makeText(this,Peer.problem(e),Toast.LENGTH_LONG).show();finish();}});}
    void releaseCamera(){if(camera!=null){camera.setPreviewCallback(null);camera.release();camera=null;}}
    protected void onStop(){if("screen".equals(mode)&&!isFinishing()){super.onStop();return;}live=false;releaseCamera();io.shutdownNow();input.shutdownNow();super.onStop();if(!isFinishing())finish();}
}
