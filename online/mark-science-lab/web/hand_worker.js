/* Classic worker: dynamic ESM import leaves importScripts available to the WASM loader. */
let landmarker = null;
let ready = false;
let lastTimestamp = -Infinity;
self.onmessage = async ({data}) => {
  if (data.type === 'init') {
    if (landmarker || ready) return;
    try {
      self.postMessage({type:'status', message:'Loading local hand model…'});
      const {FilesetResolver, HandLandmarker} = await import('./vendor/vision_bundle.mjs');
      const files = await FilesetResolver.forVisionTasks(new URL('./vendor/wasm', self.location.href).href);
      const options = {
        baseOptions:{modelAssetPath:new URL('./vendor/hand_landmarker.task',self.location.href).href, delegate:'GPU'},
        runningMode:'VIDEO', numHands:2,
        minHandDetectionConfidence:.6, minHandPresenceConfidence:.6, minTrackingConfidence:.6
      };
      try { landmarker = await HandLandmarker.createFromOptions(files, options); }
      catch {
        options.baseOptions.delegate='CPU';
        landmarker = await HandLandmarker.createFromOptions(files,options);
      }
      ready = true;
      self.postMessage({type:'ready'});
    } catch (error) {
      self.postMessage({type:'error', message:String(error?.message || error).slice(0,300)});
    }
    return;
  }
  if (data.type === 'frame') {
    const started = performance.now();
    try {
      if (!ready || !landmarker || !data.frame) return;
      const timestamp = Math.max(Number(data.timestamp) || 0, lastTimestamp + .001);
      lastTimestamp = timestamp;
      const result = landmarker.detectForVideo(data.frame, timestamp);
      self.postMessage({type:'result', timestamp, landmarks:result.landmarks || [], milliseconds:performance.now()-started});
    } catch (error) {
      self.postMessage({type:'error', message:String(error?.message || error).slice(0,300)});
    } finally {
      data.frame?.close();
    }
  }
};
