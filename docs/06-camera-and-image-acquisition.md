# Camera and image acquisition

The dashboard supports local upload, a start/stop live USB-camera feed, manual capture, and countdown capture. The live feed keeps one OpenCV device session open and refreshes only the preview while the remainder of the dashboard stays responsive. A camera error is reported clearly and no substitute result is generated. Both input methods pass into the same OpenCV pipeline.

Generated test IDs are independent of operator labels. Original uploads are retained byte-for-byte; camera frames are stored under the generated ID. The quality gate checks usable size, brightness, and focus before reaction scoring.

