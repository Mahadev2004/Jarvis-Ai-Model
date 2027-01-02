package in.jarvis.link;
import android.app.*;
import android.graphics.*;
import android.view.*;
final class Pulse extends View {
    final Home h;
    final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    static final int[] colors={0xff76edff,0xffbb96ff,0xffffb464,0xff69ffba,0xffff7799,0xff84a7ff,0xffeeeeff};
    Pulse(Home h){super(h);this.h=h;setOnClickListener(v->choose(h));setContentDescription("JARVIS appearance");}
    static void choose(Home h){
        String[] choices={"Ice","Violet","Amber","Mint","Rose","Blue","Silver","Switch orb / face"};
        new AlertDialog.Builder(h).setTitle("Appearance").setItems(choices,(d,i)->{
            android.content.SharedPreferences p=h.getSharedPreferences("look",0);
            if(i==7)p.edit().putBoolean("face",!p.getBoolean("face",false)).apply();
            else p.edit().putInt("color",i).apply();
            h.pulse.invalidate();
        }).show();
    }
    protected void onDraw(Canvas c){
        android.content.SharedPreferences p=h.getSharedPreferences("look",0);
        int accent=colors[p.getInt("color",0)];paint.setColor(accent);
        float r=getHeight()*.36f,y=getHeight()/2f,x=r+6;
        double t=android.os.SystemClock.uptimeMillis()*.002;
        if(p.getBoolean("face",false)){
            c.drawRoundRect(x-r,y-r*.83f,x+r,y+r*.83f,r*.6f,r*.6f,paint);
            paint.setColor(0xff132036);
            for(int a:new int[]{-1,1})c.drawCircle(x+a*r*.38f,y-r*.14f,r*.14f,paint);
            c.drawRoundRect(x-r*.34f,y+r*.28f,x+r*.34f,y+r*.38f,4,4,paint);
        }else for(int i=0;i<120;i++){
            double a=i*2.4+t,rad=r*(.68+.2*Math.cos(3*a+t+i*.3));
            paint.setAlpha(80+i%170);c.drawCircle(x+(float)(rad*Math.cos(a)),y+(float)(rad*Math.sin(a)),h.dp(1),paint);
        }
        paint.setColor(accent);paint.setTextSize(h.dp(17));c.drawText("J A R V I S    /    L I N K",x+2*r,y+h.dp(6),paint);
        if(isShown()&&h.hasWindowFocus())postInvalidateDelayed(80);
    }
}
