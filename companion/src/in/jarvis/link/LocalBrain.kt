package `in`.jarvis.link

import android.app.AlertDialog
import com.google.ai.edge.litertlm.*
import java.io.File
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.runBlocking

/** Optional local Gemma inference. No account or background network service. */
internal object LocalBrain {
    private val busy = AtomicBoolean()
    private const val url = "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/c6a1202a829ddd234650c1adaebfa7215c935c8b/gemma-4-E2B-it.litertlm"
    private const val hash = "3bbd6af6e175fec302cf1a0ebbbf13a0dd15a446215e20abec980042d9f27415"

    @JvmStatic fun open(h: Home) {
        val file = File(h.noBackupFilesDir,"gemma.litertlm")
        val prompt = h.entry.text.toString().trim()
        val install = !file.isFile
        if (busy.get()) { h.line("Offline","Already working."); return }
        if (!install && prompt.isEmpty()) {
            AlertDialog.Builder(h).setMessage("Enter a question before choosing Offline. Remove the local model?")
                .setPositiveButton("Remove"){ _,_ -> file.delete() }.setNegativeButton("Keep",null).show()
            return
        }
        AlertDialog.Builder(h).setTitle("Gemma 4 E2B · on device")
            .setMessage(if (install) "Download 2.48 GB from Hugging Face? Keep Link open on Wi-Fi. Review the Gemma terms at ai.google.dev/gemma/terms before accepting." else prompt.take(4000))
            .setNegativeButton("Cancel",null)
            .setPositiveButton(if(install) "Accept and download" else "Ask offline"){ _,_ ->
                if (!busy.compareAndSet(false,true)) return@setPositiveButton
                h.line("Offline",if(install) "Preparing model…" else "Thinking on this phone…")
                Thread {
                    fun post(s:String) = h.runOnUiThread { if(!h.isDestroyed) { h.line("Offline",s); h.ai.say(s) } }
                    try {
                        if(install) {
                            require(file.parentFile!!.usableSpace > 3000000000L)
                            val tmp=File(file.parentFile,"gemma.part")
                            try {
                                val digest=MessageDigest.getInstance("SHA-256")
                                val conn=URL(url).openConnection().apply { connectTimeout=30000;readTimeout=90000 }
                                conn.getInputStream().use { input ->
                                    tmp.outputStream().buffered().use { out ->
                                        val buf=ByteArray(262144)
                                        var total=0L
                                        var next=250000000L
                                        while(true){
                                            val n=input.read(buf)
                                            if(n<0) break
                                            total+=n
                                            require(total<=2481831936L)
                                            if(total>=next){ post("Downloaded "+total/1000000+" MB"); next+=250000000L }
                                            digest.update(buf,0,n)
                                            out.write(buf,0,n)
                                        }
                                    }
                                }
                                require(digest.digest().joinToString(""){"%02x".format(it)}==hash && tmp.renameTo(file))
                                post("Verified. Enter your question and select Offline again.")
                            } finally { tmp.delete() }
                        } else {
                            val cpu=Backend.CPU()
                            val e=Engine(EngineConfig(file.path,cpu,visionBackend=cpu,maxNumTokens=if(Device.tier(h)==0) 2048 else 4096,cacheDir=h.cacheDir.path))
                            try {
                                e.initialize()
                                e.createConversation(ConversationConfig()).use { chat ->
                                    val answer=StringBuilder()
                                    runBlocking { chat.sendMessageAsync(Contents.of(prompt.take(4000))).collect { answer.append(it.toString()) } }
                                    post(answer.toString())
                                }
                            } finally { e.close() }
                        }
                    } catch (ex:Throwable) { post(if(install) "Download failed. Check connection and storage." else "Inference failed. Check available memory and model compatibility.") }
                    finally { busy.set(false) }
                }.start()
            }.show()
    }
}
