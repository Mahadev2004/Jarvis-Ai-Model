package in.jarvis.link;
import android.app.*;
import android.content.*;
import android.graphics.*;
import android.hardware.display.*;
import android.media.*;
import android.media.projection.*;
import android.os.*;
import android.util.DisplayMetrics;
import android.widget.Toast;

public class Projection extends Service {
    MediaProjection session;
    VirtualDisplay screen;
    ImageReader reader;
    HandlerThread worker;
    volatile boolean active;
    long last;
    public IBinder onBind(Intent i){return null;}
    public int onStartCommand(Intent i,int flags,int id){
        if(i==null||"stop".equals(i.getAction())){stopSelf();return START_NOT_STICKY;}
        if(active)return START_NOT_STICKY;
        try{
            NotificationManager nm=getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel("projection","Screen sharing",NotificationManager.IMPORTANCE_LOW));
            PendingIntent stop=PendingIntent.getService(this,3,new Intent(this,Projection.class).setAction("stop"),PendingIntent.FLAG_IMMUTABLE);
            startForeground(71,new Notification.Builder(this,"projection").setContentTitle("Sharing screen with JARVIS")
                .setContentText("Tap to stop sharing").setContentIntent(stop).setSmallIcon(R.drawable.orb).setOngoing(true).build());
            session=getSystemService(MediaProjectionManager.class).getMediaProjection(Activity.RESULT_OK,(Intent)i.getParcelableExtra("grant"));
            session.registerCallback(new MediaProjection.Callback(){public void onStop(){stopSelf();}},new Handler(Looper.getMainLooper()));
            worker=new HandlerThread("LinkFrames");worker.start();
            DisplayMetrics dm=getResources().getDisplayMetrics();int h=Device.width(this),w=Math.max(160,h*dm.widthPixels/dm.heightPixels);
            reader=ImageReader.newInstance(w,h,PixelFormat.RGBA_8888,3);active=true;
            String paired=Peer.prefs(this).getString("wrapped","");
            new Handler(worker.getLooper()).post(()->Peer.binding.set(paired));
            reader.setOnImageAvailableListener(source->{
                try(Image image=source.acquireLatestImage()){
                    if(!active||image==null||SystemClock.elapsedRealtime()-last<220)return;
                    last=SystemClock.elapsedRealtime();
                    Image.Plane plane=image.getPlanes()[0];
                    Bitmap padded=Bitmap.createBitmap(plane.getRowStride()/plane.getPixelStride(),h,Bitmap.Config.ARGB_8888);
                    padded.copyPixelsFromBuffer(plane.getBuffer());
                    Bitmap visible=Bitmap.createBitmap(padded,0,0,w,h);
                    if(active)Lens.stream(this,"screen",Lens.jpeg(visible,h));
                    visible.recycle();if(padded!=visible)padded.recycle();
                }catch(Exception e){stopSelf();}
            },new Handler(worker.getLooper()));
            screen=session.createVirtualDisplay("JARVIS",w,h,dm.densityDpi,DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,reader.getSurface(),null,null);
            new Handler(Looper.getMainLooper()).postDelayed(()->stopSelf(id),600000);
        }catch(Exception e){Toast.makeText(this,"Screen sharing unavailable",Toast.LENGTH_LONG).show();stopSelf();}
        return START_NOT_STICKY;
    }
    public void onDestroy(){
        active=false;
        if(screen!=null)screen.release();
        if(reader!=null)reader.close();
        if(session!=null)session.stop();
        if(worker!=null)worker.quitSafely();
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
}
