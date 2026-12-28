"""Software-rendered particle fields. No image or audio capture here."""
import math
from pathlib import Path
import numpy as np
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QImage
from core.avatar import _CAM_D


def pixels(image):
    ptr = image.bits()
    ptr.setsize(image.sizeInBytes())
    return np.frombuffer(ptr, dtype=np.uint8).reshape(image.height(), image.width(), 4)


def palette(width):
    stops = [0, .23, .42, .56, .71, .88, 1]
    colors = np.array([[78,66,245],[190,66,255],[248,88,235],[126,78,255],
                       [31,157,255],[111,65,250],[164,109,255]])
    return np.stack([np.interp(np.linspace(0,1,width), stops, c)
                     for c in colors.T[::-1]], axis=1).astype('f') / 255


def tint(buf, light, colors, scratch):
    # One reusable plane avoids two full RGB temporaries at every frame.
    for channel in range(3):
        np.multiply(light, colors[:, channel], out=scratch)
        np.minimum(scratch, 255, out=scratch)
        buf[:, :, channel] = scratch


class Wave:
    """Sample a moving ribbon in 3D. Project the folds onto an additive light buffer."""
    def __init__(self):
        rng = np.random.default_rng(8)
        self.w, self.h = 900, 360
        n = 60000
        self.u = rng.uniform(-1, 1, n).astype('f')
        self.v = rng.uniform(-1, 1, n).astype('f')
        self.noise = rng.normal(size=n).astype('f') * rng.choice(
            np.float32([.004,.027,.18]), n, p=[.48,.35,.17])
        self.light = rng.uniform(.15,1,n).astype('f') * (1-self.u**6)**2
        self.scratch = np.empty((self.h,self.w),dtype="f")
        self.spread = np.maximum(0,1-self.u*self.u)**.72
        self.colors = palette(self.w)
        self.image = QImage(self.w,self.h,QImage.Format.Format_RGB32)
        self.image.fill(0xff000000)

    def paint(self,p,w,h,t,amp,thinking=False):
        u,v = self.u,self.v
        phase = t * (1.65 if thinking else .64)
        spread = self.spread
        theta = 6*u + 3.45*v + phase
        z = np.cos(theta)*spread
        y = (.28*np.sin(5.6*u-phase) + .17*np.sin(10*u+.7*phase)
             + .53*np.sin(theta)*np.cos(1.6*v+.2*phase) + .16*v
             + .095*np.sin(13*u-2.1*v+phase) + self.noise)
        x = ((u + .057*z + .03*self.noise)*.47+.5)*self.w
        y = (.5+y*spread*(.34+.16*amp))*self.h
        xi = x.astype('i').clip(0,self.w-1)
        yi = y.astype('i').clip(0,self.h-1)
        energy = np.bincount(yi*self.w+xi, self.light*(1+.38*z),
                               minlength=self.w*self.h).reshape(self.h,self.w).astype('f')
        # Soft bloom around dense crests, sparse dust between them.
        haze = energy
        for gap in (1,2,4):
            haze = (haze+np.roll(haze,gap,0)+np.roll(haze,-gap,0)+
                    np.roll(haze,gap,1)+np.roll(haze,-gap,1))*.2
        lum = (energy*179 + haze*142)*(1+amp*.58)
        tint(pixels(self.image),lum,self.colors,self.scratch)
        width = min(w*.92,h*2.05)
        height = width*self.h/self.w
        p.drawImage(QRectF((w-width)/2,(h-height)/2,width,height),self.image)


class Face:
    """Use the host's posed mesh, including its timed lip, jaw and eyelid rig."""
    def __init__(self,avatar):
        self.av = avatar
        self.size = 560
        self.scratch = np.empty((self.size,self.size),dtype="f")
        self.colors = palette(self.size)*1.65
        self.colors[:,2] *= np.linspace(1.2,.45,self.size)
        self.colors[:,1] *= .88
        self.image = QImage(self.size,self.size,QImage.Format.Format_RGB32)
        rng = np.random.default_rng(79)
        abc = avatar._v0[avatar._f]
        area = np.linalg.norm(np.cross(abc[:,1]-abc[:,0],abc[:,2]-abc[:,0]),axis=1)
        self.ids = avatar._f[rng.choice(len(area),27000,p=area/area.sum())]
        self.weights = rng.dirichlet([1,1,1],len(self.ids)).astype('f')
        self.lights = rng.uniform(20,190,len(self.ids)).astype('f')

        # Sample the original concept as a textured 3D point cloud around the
        # canonical face. The centre of the mouth and eyes belong to the rig.
        texture = QImage(str(Path(__file__).with_name("portrait.png"))).convertToFormat(QImage.Format.Format_RGB32)
        if texture.width()!=1672:
            raise ValueError("Unexpected portrait texture")
        rgba = pixels(texture)
        light = rgba[:,:,:3].max(axis=2)
        iy,ix = np.where(light[50:886,250:1420]>15)
        iy+=50
        ix+=250
        x,y = (ix-836)/288,(385-iy)/253
        weight = np.clip((y-.27)*6,0,1)
        weight = np.maximum(weight, np.clip((abs(x)-.52)*7,0,1))
        weight = np.maximum(weight, np.clip((-y-1.01)*9,0,1))
        keep = rng.random(len(ix)) < weight*.58
        x,y = x[keep],y[keep]
        z = np.sqrt(np.maximum(0,1-(x/.85)**2-((y-.24)/1.12)**2))*.52
        z += rng.normal(0,.024,len(z))
        self.cloud = np.array([x,y,z],dtype='f')
        self.radiance = light[iy[keep],ix[keep]].astype('f')*.48

    def paint(self,p,w,h):
        av,s = self.av,self.size
        r = s*.292
        cx,cy = s*.5,s*.418
        self.image.fill(0xff000000)
        verts,norms = av._pose()
        k = _CAM_D*r/np.maximum(.35,_CAM_D-verts[:,2])
        xs,ys = cx+verts[:,0]*k,cy-verts[:,1]*k
        fg,black = QColor('#edecff'),QColor('#000000')
        q = QPainter(self.image)
        try:
            av._paint_surface(q,xs,ys,norms,verts,fg,black,av._glow)
            av._paint_features(q,xs,ys,norms,r,fg,QColor('#ffffff'),black,av._glow)
        finally:
            q.end()
        # Persistent barycentric samples move with the jaw instead of sliding over it.
        def sample(field):
            return np.einsum('ij,ij->i',field[self.ids],self.weights)
        x,y = sample(xs).astype('i'),sample(ys).astype('i')
        facing = sample(norms[:,2])
        ok = (x>=0)&(x<s)&(y>=0)&(y<s)&(facing>.025)
        buf = pixels(self.image)
        val = buf[:,:,0].astype('f')*.47
        val *= np.clip((np.arange(s)[:,None]-cy)/r*2.3+1.76,0,1)
        cyaw,syaw = math.cos(av._yaw),math.sin(av._yaw)
        cp,sp = math.cos(av._pitch),math.sin(av._pitch)
        u,v,d = self.cloud
        side_x = u*cyaw+d*syaw
        depth = d*cyaw-u*syaw
        side_y = v*cp-depth*sp
        scale = r*_CAM_D/(_CAM_D-depth*cp-v*sp)
        xx = (cx+side_x*scale).astype('i')
        yy = (cy-side_y*scale).astype('i')
        valid = (xx>=0)&(xx<s)&(yy>=0)&(yy<s)
        val += np.bincount(yy[valid]*s+xx[valid],self.radiance[valid],minlength=s*s).reshape(s,s)
        np.add.at(val,(y[ok],x[ok]),self.lights[ok]*(1.26-.72*facing[ok])*np.clip((y[ok]-cy)/r*2+1.8,0,1))
        val *= np.clip((s*.99-np.arange(s)[:,None])/(s*.23),0,1)
        tint(buf,val,self.colors,self.scratch)
        side=min(h*.98,w*.94)
        p.drawImage(QRectF((w-side)/2,(h-side)/2,side,side),self.image)

class Core:
    """An independent, audio-responsive wireframe with perspective projection."""
    def __init__(self):
        t = np.linspace(0,2*math.pi,62)
        S,C=np.sin(t),np.cos(t)
        rings=[]
        for a in np.linspace(-1.34,1.34,13):
            rings.append([C*math.cos(a),S*0+math.sin(a),S*math.cos(a)])
        for a in np.linspace(0,math.pi,13,endpoint=False):
            rings.append([C*math.cos(a),S,C*math.sin(a)])
        self.mesh=np.asarray(rings).transpose(0,2,1)
        self.zoom=1
        self.yaw=self.pitch=0
        self.offset=[0,0]
        self.fixed=None

    def paint(self,p,w,h,t,amp,tint="Iris"):
        from glass import TINTS, alpha
        from PyQt6.QtGui import QPen
        light, mid, cool = TINTS[tint]
        from PyQt6.QtCore import QPointF
        from PyQt6.QtGui import QPolygonF, QRadialGradient
        if self.fixed is not None:
            t,amp=self.fixed,0
        r=max(1,min(w,h)*.304*self.zoom)
        p.save()
        p.translate(QPointF(w*(.5+self.offset[0]),h*(.5+self.offset[1])))
        g=QRadialGradient(0,0,r*1.35)
        for pos,col in [(0,QColor('#ffffff')),(.06+amp*.06,QColor(light)),(.18,QColor(mid)),
                        (.42,alpha(cool,98)),(.71,alpha(mid,65)),(1,alpha(mid,0))]:
            g.setColorAt(pos,col)
        p.setBrush(g)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(),1.35*r,1.35*r)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # A double helix projected inside the shells, with orbiting dust.
        for arm in (0,math.pi):
            trail=QPolygonF()
            for i in range(140):
                f=i/139
                phase=arm+f*math.tau*3+t*1.35+self.yaw
                radius=r*(.08+.22*math.sin(math.pi*f)+amp*.045)
                z=math.cos(phase)*radius
                scale=1/(1-z/(3*r))
                x=math.sin(phase)*radius
                y=r*(f-.5)*.94
                tilt=.48+self.pitch
                trail.append(QPointF(scale*(x*math.cos(tilt)-y*math.sin(tilt)),
                                      scale*(x*math.sin(tilt)+y*math.cos(tilt))))
            for shade,opacity,width in [(cool,52,6),(light,188,1.3)]:
                p.setPen(QPen(alpha(shade,opacity),width))
                p.drawPolyline(trail)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(88):
            theta=i*2.39996+t*(.04+.009*(i%9))+self.yaw
            depth=math.sin(theta)
            distance=r*(1.13+.31*((i*37)%91)/91)
            size=(1.4+depth)*min(1,r/120)
            p.setBrush(alpha(light if i%4 else cool,int(116+75*depth)))
            p.drawEllipse(QPointF(distance*math.cos(theta),distance*depth*math.sin(.18*i+self.pitch)),size,size)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(120):
            angle=math.tau*i/120
            length=(.025+.06*amp)*(1+math.sin(9*angle+3*t)*.67)
            p.setPen(QPen(alpha(light,132 if i%5 else 218),1.25))
            unit=QPointF(math.cos(angle),math.sin(angle))
            p.drawLine(unit*(r*1.065),unit*(r*(1.065+length)))
        for j in range(3):
            a=self.yaw+t*(.14 if j!=1 else -.21)
            b=self.pitch+.28+j*.73
            c,s,d,e=math.cos(a),math.sin(a),math.cos(b),math.sin(b)
            x,y,z=(self.mesh*(1-.23*j+amp*.035)).transpose(2,0,1)
            u=x*c+z*s
            v=z*c-x*s
            k=r*4/(4-v*d-y*e)
            p.setPen(QPen(alpha((light, cool, light)[j],(78,117,175)[j]),1))
            for X,Y in zip(k*u,k*(y*d-v*e)):
                p.drawPolyline(QPolygonF([QPointF(i,l) for i,l in zip(X,Y)]))
        p.setPen(QPen(alpha(light,210),1.25))
        p.rotate(math.sin(t*.42)*26)
        p.drawEllipse(QPointF(),r*1.22,r*.23)
        p.restore()
