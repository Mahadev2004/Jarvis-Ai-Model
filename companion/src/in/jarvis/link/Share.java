package in.jarvis.link;

import android.app.*;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.*;
import android.util.Base64;
import android.widget.*;
import java.io.*;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.zip.*;
import org.json.*;

final class Share {
    static final ExecutorService work=Executors.newSingleThreadExecutor();
    static final long MAX=1073741824L;
    final Home h;
    final TextView progress;
    volatile boolean pause,busy;
    Runnable last;
    File save;
    String saveName;
    Share(Home h,TextView progress){this.h=h;this.progress=progress;}
    void status(String s){h.runOnUiThread(()->{if(!h.isDestroyed())progress.setText(s);});}
    static String hash(byte[] bytes)throws Exception{
        StringBuilder s=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))
            s.append(Character.forDigit((b&255)>>4,16)).append(Character.forDigit(b&15,16));
        return s.toString();
    }
    interface Job{void run()throws Exception;}
    void run(Job job){
        if(busy){status("A transfer is running.");return;}
        String paired=Peer.prefs(h).getString("wrapped","");
        last=()->{if(paired.equals(Peer.prefs(h).getString("wrapped","")))run(job);else status("Pairing changed. Select files again.");};
        busy=true;pause=false;
        final String pin=Peer.prefs(h).getString("pin","");
        work.execute(()->{
            try{
                if(pin.isEmpty()||!pin.equals(Peer.prefs(h).getString("pin","")))throw new IOException("Pair your laptop first.");
                Peer.binding.set(paired);job.run();
            }catch(Exception e){status(pause?"Paused · choose Resume":Peer.problem(e)+" · retry in Share");}
            finally{Peer.binding.remove();busy=false;}
        });
    }
    void menu(){
        String[] options={"Send files","Receive from laptop","Send folder as ZIP","Pause","Resume / retry","Send clipboard","Receive clipboard","Sync selected folder now","Transfer history"};
        new AlertDialog.Builder(h).setTitle("Share · laptop approval required").setItems(options,(d,i)->{
            if(i==0)h.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true),31);
            if(i==1)catalog();
            if(i==2)h.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION),33);
            if(i==3)pause=true;
            if(i==4){if(last!=null)last.run();else status("Select the same file again to resume.");}
            if(i==5){
                ClipData clip=h.getSystemService(ClipboardManager.class).getPrimaryClip();
                CharSequence s=clip==null?null:clip.getItemAt(0).getText();
                if(s!=null)sendText(s.toString());else status("Copy some text first.");
            }
            if(i==6)run(()->{
                String s=Peer.call(h,"paste",new JSONObject()).getString("text");
                if(s.isEmpty()){status("Share text from the laptop first.");return;}
                h.runOnUiThread(()->new AlertDialog.Builder(h).setTitle("Laptop text").setMessage(s)
                    .setNegativeButton("Cancel",null).setPositiveButton("Copy",(a,b)->h.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("JARVIS",s))).show());
            });
            if(i==7){
                String folder=Peer.prefs(h).getString("folder","");
                if(folder.isEmpty())status("Select a folder first.");else folder(Uri.parse(folder));
            }
            if(i==8)new AlertDialog.Builder(h).setTitle("Recent transfers").setMessage(Peer.prefs(h).getString("history","None yet")).setPositiveButton("Done",null).show();
        }).show();
    }
    void sent(String s){
        String log=new Date()+"\n"+s+"\n\n"+Peer.prefs(h).getString("history","");
        Peer.prefs(h).edit().putString("history",log.substring(0,Math.min(log.length(),2400))).apply();
        status(s);
    }
    void sendText(String s){
        if(s.isEmpty()||s.length()>4096){status("Select 1–4096 characters.");return;}
        new AlertDialog.Builder(h).setTitle("Share text with paired laptop?").setMessage(s)
            .setNegativeButton("Cancel",null).setPositiveButton("Send",(a,b)->run(()->{
                Peer.call(h,"clip",new JSONObject().put("text",s));status("Text available in laptop Link controls.");
            })).show();
    }
    void receiveIntent(){
        Intent i=h.getIntent();
        if(i.getBooleanExtra("shareFiles",false)){i.removeExtra("shareFiles");files(i);}
        if(i.hasExtra("shareText")){String s=i.getStringExtra("shareText");i.removeExtra("shareText");sendText(s);}
    }
    void files(Intent i){
        ArrayList<Uri> items=new ArrayList<>();
        if(i.getData()!=null)items.add(i.getData());
        else if(i.getClipData()!=null)for(int k=0;k<i.getClipData().getItemCount();k++)items.add(i.getClipData().getItemAt(k).getUri());
        if(items.isEmpty()||items.size()>30){status("Select 1–30 files.");return;}
        new AlertDialog.Builder(h).setTitle("Send "+items.size()+" files to laptop?").setMessage("Open Link controls on your laptop and enable Receive files. Up to 1 GB per file.")
            .setNegativeButton("Cancel",null).setPositiveButton("Send",(a,b)->run(()->{
                for(Uri u:items){
                    if(u==null||!"content".equals(u.getScheme()))throw new IOException("Unsupported file.");
                    String name="shared.bin";
                    try(Cursor c=h.getContentResolver().query(u,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
                        if(c!=null&&c.moveToFirst())name=c.getString(0);
                    }
                    File tmp=File.createTempFile("send",".part",h.getCacheDir());
                    try{
                        status("Preparing "+name);
                        try(InputStream in=h.getContentResolver().openInputStream(u);OutputStream out=new FileOutputStream(tmp)){copy(in,out,MAX);}
                        upload(tmp,name);
                    }finally{tmp.delete();}
                }
            })).show();
    }
    long copy(InputStream in,OutputStream out,long max)throws IOException{
        byte[] buf=new byte[65536];long total=0;
        for(int n;(n=in.read(buf))!=-1;){
            if(pause)throw new IOException("Paused");
            if((total+=n)>max)throw new IOException("File too large.");
            out.write(buf,0,n);
        }
        return total;
    }
    void folder(Uri tree){
        new AlertDialog.Builder(h).setTitle("Send folder snapshot?").setMessage("Include subfolders, up to 500 entries and 1 GB. Only share a folder you trust.")
            .setNegativeButton("Cancel",null).setPositiveButton("Send ZIP",(a,b)->run(()->{
                status("Packing folder…");
                File tmp=File.createTempFile("folder",".zip",h.getCacheDir());
                try{
                    try(ZipOutputStream out=new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(tmp)))){
                        zip(tree,DocumentsContract.getTreeDocumentId(tree),"",out,new long[]{0,MAX},0);
                    }
                    upload(tmp,"Phone folder.zip");
                }finally{tmp.delete();}
            })).show();
    }
    void zip(Uri tree,String id,String prefix,ZipOutputStream out,long[] budget,int depth)throws Exception{
        if(depth>12)throw new IOException("Too many folder levels.");
        Uri children=DocumentsContract.buildChildDocumentsUriUsingTree(tree,id);
        try(Cursor c=h.getContentResolver().query(children,new String[]{"document_id","_display_name","mime_type"},null,null,null)){
            if(c==null)throw new IOException("Cannot read folder.");
            while(c.moveToNext()){
                String name=c.getString(1);
                if(++budget[0]>500||name.equals(".")||name.equals("..")||name.contains("/")||name.contains("\\")||name.contains(":"))throw new IOException("Unsupported folder contents.");
                if(DocumentsContract.Document.MIME_TYPE_DIR.equals(c.getString(2)))zip(tree,c.getString(0),prefix+name+"/",out,budget,depth+1);
                else{
                    ZipEntry e=new ZipEntry(prefix+name);e.setTime(0);out.putNextEntry(e);
                    try(InputStream in=h.getContentResolver().openInputStream(DocumentsContract.buildDocumentUriUsingTree(tree,c.getString(0)))){budget[1]-=copy(in,out,budget[1]);}
                    out.closeEntry();
                }
            }
        }
    }
    void upload(File f,String name)throws Exception{
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        digest.update(name.getBytes("UTF-8"));
        try(InputStream in=new FileInputStream(f)){
            byte[] temp=new byte[65536];for(int n;(n=in.read(temp))!=-1;)digest.update(temp,0,n);
        }
        String id=hash(digest.digest()).substring(0,32);
        JSONObject r=Peer.call(h,"offer",new JSONObject().put("name",name).put("size",f.length()).put("id",id));
        if(r.has("saved")){status("Already delivered · "+r.getString("saved"));return;}
        long at=r.getLong("offset");
        try(RandomAccessFile in=new RandomAccessFile(f,"r")){
            in.seek(at);
            int size=Device.chunk(h);
            while(at<f.length()){
                if(pause)throw new IOException("Paused");
                byte[] data=new byte[(int)Math.min(size,f.length()-at)];in.readFully(data);
                JSONObject ack=Peer.call(h,"push",new JSONObject().put("id",id).put("offset",at)
                    .put("data",Base64.encodeToString(data,2)).put("sha",hash(data)));
                at=ack.getLong("offset");
                status("Sending "+name+" · "+100*at/f.length()+"%");
            }
        }
        sent("Delivered · "+Peer.call(h,"finish",new JSONObject().put("id",id)).getString("saved"));
    }
    void catalog(){
        run(()->{
            JSONArray rows=Peer.call(h,"catalog",new JSONObject()).getJSONArray("files");
            String[] names=new String[rows.length()];
            if(names.length==0){status("Choose files in laptop Link controls first.");return;}
            for(int i=0;i<names.length;i++)names[i]=rows.getJSONObject(i).getString("name");
            h.runOnUiThread(()->new AlertDialog.Builder(h).setTitle("From laptop").setItems(names,(d,i)->download(rows.optJSONObject(i))).show());
        });
    }
    void download(JSONObject row){
        run(()->{
            String id=row.getString("id"),name=row.getString("name");
            long size=row.getLong("size");
            if(!id.matches("[a-f0-9]{32}")||size<0||size>MAX)throw new IOException("Invalid file.");
            File f=new File(h.getCacheDir(),id+".part");
            try(RandomAccessFile file=new RandomAccessFile(f,"rw")){
                long at=file.length();file.seek(at);
                while(at<size){
                    if(pause)throw new IOException("Paused");
                    JSONObject chunk=Peer.call(h,"pull",new JSONObject().put("limit",Device.chunk(h)).put("id",id).put("offset",at));
                    byte[] data=Base64.decode(chunk.getString("data"),2);
                    if(data.length==0||at+data.length>size||!hash(data).equals(chunk.getString("sha")))throw new IOException("Invalid file block.");
                    file.write(data);at+=data.length;status("Receiving "+name+" · "+100*at/size+"%");
                }
                if(file.length()!=size)throw new IOException("Reselect the file.");
            }
            h.runOnUiThread(()->{
                save=f;saveName=name;
                h.startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/octet-stream").putExtra(Intent.EXTRA_TITLE,name),32);
            });
        });
    }
    void result(int request,Intent intent){
        if(request==31)files(intent);
        if(request==32&&save!=null){
            File src=save;String name=saveName;
            run(()->{
                try(InputStream i=new FileInputStream(src);OutputStream o=h.getContentResolver().openOutputStream(intent.getData(),"wt")){copy(i,o,MAX);}
                src.delete();sent("Saved · "+name);
            });
        }
        if(request==33){
            Uri u=intent.getData();
            try{h.getContentResolver().takePersistableUriPermission(u,Intent.FLAG_GRANT_READ_URI_PERMISSION);Peer.prefs(h).edit().putString("folder",u.toString()).apply();}catch(Exception ignored){}
            folder(u);
        }
    }
}
