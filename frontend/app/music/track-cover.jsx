import Image from "next/image";

export default function TrackCover({ track, fallback: Icon, size = 40 }) {
  return track.thumbnail_url ? <Image src={track.thumbnail_url} alt="" width={size} height={size}
    className="music-cover-art" draggable={false} unoptimized /> : <Icon size={19} aria-hidden="true" />;
}
