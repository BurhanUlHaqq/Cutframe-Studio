import { proxyUpload } from "../../upload-proxy";

export const runtime = "nodejs";

export function POST(request) {
  return proxyUpload(request, "music/upload/", "Cutframe could not transfer the audio to the render server.");
}
