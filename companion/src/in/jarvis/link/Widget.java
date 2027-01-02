package in.jarvis.link;
import android.app.*;
import android.appwidget.*;
import android.content.*;
import android.widget.RemoteViews;

public final class Widget extends AppWidgetProvider {
    public void onUpdate(Context c,AppWidgetManager m,int[] ids){
        for(int id:ids){
            RemoteViews v=new RemoteViews(c.getPackageName(),R.layout.widget);
            String[] actions={"voice","share","vision"};
            int[] views={R.id.voice,R.id.share,R.id.vision};
            for(int n=0;n<3;n++)v.setOnClickPendingIntent(views[n],PendingIntent.getActivity(c,n,new Intent(c,Home.class)
                .setAction("in.jarvis.link."+actions[n]),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT));
            m.updateAppWidget(id,v);
        }
    }
}
