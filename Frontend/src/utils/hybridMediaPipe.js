import { FilesetResolver, HandLandmarker, PoseLandmarker } from "@mediapipe/tasks-vision";

const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20], [0, 17],
];

const POSE_CONNECTIONS = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24], [23, 24],
];

let handLandmarker = null;
let poseLandmarker = null;
let initPromise = null;
let lastVideoTs = 0;

export async function initHybridMediaPipe() {
  if (handLandmarker && poseLandmarker) {
    return { handLandmarker, poseLandmarker };
  }
  if (initPromise) return initPromise;

  initPromise = (async () => {
    const vision = await FilesetResolver.forVisionTasks("/mediapipe/wasm");

    const createWithDelegate = async (delegate) => {
      const h = await HandLandmarker.createFromOptions(vision, {
        baseOptions: { modelAssetPath: "/mp_models/hand_landmarker.task", delegate },
        runningMode: "VIDEO",
        numHands: 2,
        minHandDetectionConfidence: 0.5,
        minHandPresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      });
      const p = await PoseLandmarker.createFromOptions(vision, {
        baseOptions: { modelAssetPath: "/mp_models/pose_landmarker.task", delegate },
        runningMode: "VIDEO",
        minPoseDetectionConfidence: 0.5,
        minPosePresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      });
      return { h, p };
    };

    try {
      const { h, p } = await createWithDelegate("GPU");
      handLandmarker = h;
      poseLandmarker = p;
    } catch {
      const { h, p } = await createWithDelegate("CPU");
      handLandmarker = h;
      poseLandmarker = p;
    }

    return { handLandmarker, poseLandmarker };
  })();

  return initPromise;
}

export function runHybridDetection(canvasOrImage) {
  if (!handLandmarker || !poseLandmarker) {
    return { poseResult: null, handResult: null, handDetected: false, kp: null };
  }

  let ts = Math.round(performance.now());
  if (ts <= lastVideoTs) ts = lastVideoTs + 1;
  lastVideoTs = ts;

  const poseResult = poseLandmarker.detectForVideo(canvasOrImage, ts);
  const handResult = handLandmarker.detectForVideo(canvasOrImage, ts);
  const handDetected = Boolean(handResult?.landmarks?.length);
  const kp = handDetected ? extractSiformerKeypoints(poseResult, handResult) : null;

  return { poseResult, handResult, handDetected, kp };
}

export function extractSiformerKeypoints(poseResult, handResult) {
  const bodyFeatures = new Array(24).fill(0);
  let lHandFeatures = new Array(42).fill(0);
  let rHandFeatures = new Array(42).fill(0);

  if (poseResult?.landmarks?.length) {
    const lms = poseResult.landmarks[0];
    const neckX = (lms[11].x + lms[12].x) / 2;
    const neckY = (lms[11].y + lms[12].y) / 2;

    let headMetric = Math.hypot(lms[11].x - lms[12].x, lms[11].y - lms[12].y);
    if (headMetric === 0) {
      headMetric = Math.hypot(neckX - lms[0].x, neckY - lms[0].y);
    }

    if (headMetric > 0) {
      const startX = neckX - 3 * headMetric;
      const startY = lms[2].y + headMetric;
      const endX = neckX + 3 * headMetric;
      const endY = startY - 6 * headMetric;

      const bodyPts = [
        [lms[0].x, lms[0].y], [neckX, neckY], [lms[5].x, lms[5].y],
        [lms[2].x, lms[2].y], [lms[8].x, lms[8].y], [lms[7].x, lms[7].y],
        [lms[12].x, lms[12].y], [lms[11].x, lms[11].y], [lms[14].x, lms[14].y],
        [lms[13].x, lms[13].y], [lms[16].x, lms[16].y], [lms[15].x, lms[15].y],
      ];

      for (let i = 0; i < bodyPts.length; i++) {
        const [x, y] = bodyPts[i];
        bodyFeatures[i * 2] = endX !== startX ? (x - startX) / (endX - startX) : 0;
        bodyFeatures[i * 2 + 1] = startY !== endY ? (y - endY) / (startY - endY) : 0;
      }
    }
  }

  const normalizeHand = (handLms) => {
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const lm of handLms) {
      if (lm.x < minX) minX = lm.x;
      if (lm.x > maxX) maxX = lm.x;
      if (lm.y < minY) minY = lm.y;
      if (lm.y > maxY) maxY = lm.y;
    }

    const width = maxX - minX;
    const height = maxY - minY;
    let deltaX;
    let deltaY;
    if (width > height) {
      deltaX = 0.1 * width;
      deltaY = deltaX + (width - height) / 2;
    } else {
      deltaY = 0.1 * height;
      deltaX = deltaY + (height - width) / 2;
    }

    const startX = minX - deltaX;
    const endX = maxX + deltaX;
    const startY = minY - deltaY;
    const endY = maxY + deltaY;

    const out = new Array(42).fill(0);
    for (let i = 0; i < handLms.length; i++) {
      out[i * 2] = endX !== startX ? (handLms[i].x - startX) / (endX - startX) : 0;
      out[i * 2 + 1] = endY !== startY ? (handLms[i].y - startY) / (endY - startY) : 0;
    }
    return out;
  };

  if (handResult?.landmarks?.length) {
    for (let i = 0; i < handResult.landmarks.length; i++) {
      const handLms = handResult.landmarks[i];
      const label = handResult.handednesses?.[i]?.[0]?.categoryName;
      if (label === "Left") {
        lHandFeatures = normalizeHand(handLms);
      } else {
        rHandFeatures = normalizeHand(handLms);
      }
    }
  }

  return [...bodyFeatures, ...lHandFeatures, ...rHandFeatures];
}

export function drawLandmarksOnCanvas(ctx, w, h, poseResult, handResult) {
  const drawGroup = (landmarks, connections, dotColor) => {
    ctx.strokeStyle = "rgba(200, 255, 230, 0.85)";
    ctx.lineWidth = 1.5;
    for (const [s, e] of connections) {
      if (s < landmarks.length && e < landmarks.length) {
        ctx.beginPath();
        ctx.moveTo(landmarks[s].x * w, landmarks[s].y * h);
        ctx.lineTo(landmarks[e].x * w, landmarks[e].y * h);
        ctx.stroke();
      }
    }
    ctx.fillStyle = dotColor;
    for (const lm of landmarks) {
      ctx.beginPath();
      ctx.arc(lm.x * w, lm.y * h, 3.5, 0, Math.PI * 2);
      ctx.fill();
    }
  };

  if (poseResult?.landmarks?.length) {
    drawGroup(poseResult.landmarks[0], POSE_CONNECTIONS, "#00DC82");
  }
  if (handResult?.landmarks?.length) {
    for (const handLms of handResult.landmarks) {
      drawGroup(handLms, HAND_CONNECTIONS, "#FFC800");
    }
  }
}
