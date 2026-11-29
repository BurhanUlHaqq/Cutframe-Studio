import { proxyUpload } from "../../upload-proxy";

export const runtime = "nodejs";

export function POST(request) {
  return proxyUpload(request, "jobs/upload/", "Cutframe could not transfer the video to the render server.");
}
