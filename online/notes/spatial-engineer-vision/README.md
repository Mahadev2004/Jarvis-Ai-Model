# Mark Spatial Engineer — Vision Controls Pack

Adds the old visualizer-style live camera preview and local hand-landmark overlay to `spatial_engineer`.

## What changes
- visible mirrored webcam preview inside the workbench
- MediaPipe hand skeleton overlay so you can see what is detected
- live hand count, gesture mode and inference timing
- camera picker with laptop/internal camera preference and Phone Link/mobile camera de-prioritization
- one-hand pinch + movement rotates the engineering view
- two simultaneous pinches zoom the engineering view
- camera stream stops when the tab is hidden/closed

The camera frames stay in the browser hand-tracking path and are not posted to the Mark Python server.

## Requirements
Install the original `mark-lvi-spatial-engineer-pack` first. This pack patches only its browser assets.

## Test gestures
1. Select the laptop webcam from the Camera dropdown.
2. Enable hand control and allow camera permission.
3. Confirm the preview is visible and the skeleton follows your hand.
4. Thumb + index pinch on one hand; while maintaining the pinch, move the hand to rotate.
5. Pinch on both hands and change the distance between them to zoom.
6. Release fingers to return to idle.

If the preview works but landmarks do not appear, the UI will show `No hand detected`; improve lighting, keep the full hand visible, and use a plain background for the first test.
