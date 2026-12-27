import { useEffect } from "react";
import {
  ArrowLeftIcon,
  CpuIcon,
  GithubIcon,
  GlobeIcon,
  GraduationCapIcon,
  LinkedinIcon,
  MailIcon,
  RadioIcon,
  SparklesIcon,
  TargetIcon,
  ZapIcon,
} from "../components/Icons";
import "../styles/AboutPage.css";

const team = [
  {
    name: "Firli Hanifurahman",
    role: "Developer",
    univ: "Politeknik Negeri Batam",
    photo: "/assets/Ireng.png",
    github: "https://github.com/Firli-stack",
    linkedin: "https://www.linkedin.com/in/firli-hanifurahman/",
    email: "mailto:firlihanifurahman753@Gmail.com",
    bio: "Fokus pada arsitektur Edge IoT, efisiensi komputasi (Smart Standby), komunikasi real-time WebSocket, umpan balik audio Active Buzzer, dan dashboard telemetri perangkat.",
  },
  {
    name: "Marsel V.P Naibaho",
    role: "Developer",
    univ: "Politeknik Negeri Batam",
    photo: "/assets/Ireng2.png",
    github: "https://github.com/tamanaibaho",
    linkedin:
      "https://www.linkedin.com/in/marsel-naibaho-648a70333?utm_source=share&utm_campaign=share_via&utm_content=profile&utm_medium=android_app",
    email: "mailto:marselvicentiuspaltakmanaibaho@Gmail.com",
    bio: "Fokus pada pemodelan AI Computer Vision, optimasi model MediaPipe & TFLite, serta interaksi pengguna.",
  },
];

export function AboutPage({ onBack }) {
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  return (
    <div className="ab-root">
      <header className="ab-header">
        <button className="ab-back-btn" onClick={onBack}>
          <ArrowLeftIcon size={20} /> Kembali ke Beranda
        </button>

        <div className="ab-logo-group">
          <div className="ab-logo-mark">
            <img
              src="/assets/Bridge.png"
              alt="BridgeCom"
              style={{ width: 44, height: 44, borderRadius: "50%", objectFit: "cover" }}
            />
          </div>
          <span style={{ fontWeight: 700, fontSize: 20, color: "#003087" }}>
            BridgeCom
          </span>
        </div>
      </header>

      <section className="ab-hero">
        <div className="ab-badge">
          <SparklesIcon size={18} stroke="#005DFF" /> Tentang Proyek &amp; Pengembang
        </div>

        <h1 className="ab-title">
          Menjembatani Komunikasi Tanpa Batas dengan Kecerdasan Buatan &amp; IoT
        </h1>

        <p className="ab-desc">
          BridgeCom lahir dari inisiatif Project-Based Learning (PBL) dan riset Tugas Akhir di
          <strong> Politeknik Negeri Batam</strong> untuk menghadirkan solusi teknologi inklusif
          yang nyata bagi penyandang Tuli di Indonesia.
        </p>
      </section>

      <div className="ab-grid-3">
        <div className="ab-card">
          <div className="ab-card-icon">
            <SparklesIcon size={30} stroke="#005DFF" />
          </div>
          <h3 className="ab-card-title">Inklusivitas Sosial</h3>
          <p className="ab-card-text">
            Membuka akses komunikasi dua arah yang setara antara penyandang Tuli dan masyarakat
            umum, khususnya dalam proses belajar mengajar di lingkungan kampus.
          </p>
        </div>

        <div className="ab-card">
          <div className="ab-card-icon">
            <CpuIcon size={30} stroke="#005DFF" />
          </div>
          <h3 className="ab-card-title">Edge AI &amp; Computer Vision</h3>
          <p className="ab-card-text">
            Memanfaatkan MediaPipe Hands dan model deep learning TensorFlow Lite untuk mengenali
            pola gerakan BISINDO secara presisi dan real-time.
          </p>
        </div>

        <div className="ab-card">
          <div className="ab-card-icon">
            <GlobeIcon size={30} stroke="#005DFF" />
          </div>
          <h3 className="ab-card-title">Komunikasi Real-Time &amp; Edge IoT</h3>
          <p className="ab-card-text">
            Berjalan mandiri (offline-first) di Raspberry Pi 4 dengan protokol WebSocket berlatensi
            rendah, manajemen siaga cerdas (Smart Standby), serta umpan balik audio lokal Active
            Buzzer.
          </p>
        </div>
      </div>

      <div className="ab-story-section">
        <div className="ab-story-content">
          <span className="ab-section-tag">
            <SparklesIcon size={16} stroke="#005DFF" /> Visi &amp; Misi BridgeCom
          </span>
          <h2 className="ab-story-title">
            Teknologi Cerdas untuk Merangkul Keberagaman
          </h2>
          <p className="ab-story-p">
            Bahasa Isyarat Indonesia (BISINDO) adalah sarana komunikasi utama bagi teman Tuli.
            Namun, kendala komunikasi sering kali muncul karena keterbatasan pemahaman masyarakat
            umum terhadap bahasa isyarat.
          </p>
          <p className="ab-story-p">
            Melalui <strong>BridgeCom</strong>, kami menciptakan jembatan digital yang mampu
            menerjemahkan gesture BISINDO menjadi teks dan informasi secara instan, mendukung
            terciptanya lingkungan pendidikan dan publik yang ramah disabilitas.
          </p>

          <div className="ab-story-points">
            <div className="ab-story-point-item">
              <TargetIcon size={16} stroke="#005DFF" /> Real-time AI Translation
            </div>
            <div className="ab-story-point-item">
              <RadioIcon size={16} stroke="#005DFF" /> Edge Telemetry Enabled
            </div>
            <div className="ab-story-point-item">
              <GraduationCapIcon size={16} stroke="#005DFF" /> Campus Inclusivity Focus
            </div>
            <div className="ab-story-point-item">
              <ZapIcon size={16} stroke="#005DFF" /> Edge-Optimized Speed
            </div>
          </div>
        </div>

        <div className="ab-story-media">
          <div className="ab-logo-frame">
            <img src="/assets/Bridge.png" alt="BridgeCom Official Emblem" />
          </div>
        </div>
      </div>

      <section className="ab-team-section">
        <span className="ab-section-tag">Tim Pengembang</span>
        <h2 style={{ fontSize: 34, fontWeight: 800, marginTop: 4, color: "#000" }}>
          Orang di Balik BridgeCom
        </h2>
        <p style={{ color: "#334155", fontSize: 18, marginTop: 8, fontWeight: 500 }}>
          Mahasiswa Teknik Informatika — Politeknik Negeri Batam
        </p>

        <div className="ab-team-grid">
          {team.map((member) => (
            <div key={member.name} className="ab-team-card">
              <div className="ab-team-avatar">
                <img
                  src={member.photo}
                  alt={member.name}
                  onError={(e) => {
                    e.target.style.display = "none";
                    e.target.parentNode.innerText = member.name.charAt(0);
                    e.target.parentNode.style.display = "flex";
                    e.target.parentNode.style.alignItems = "center";
                    e.target.parentNode.style.justifyContent = "center";
                    e.target.parentNode.style.fontSize = "40px";
                    e.target.parentNode.style.fontWeight = "bold";
                    e.target.parentNode.style.color = "#005DFF";
                  }}
                />
              </div>
              <h3 className="ab-member-name">{member.name}</h3>
              <span className="ab-member-role">
                {member.role} • {member.univ}
              </span>
              <p className="ab-member-bio">{member.bio}</p>

              <div className="ab-social-wrap">
                <a
                  href={member.github}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="ab-social-btn"
                  title="GitHub"
                >
                  <GithubIcon />
                </a>
                <a
                  href={member.linkedin}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="ab-social-btn"
                  title="LinkedIn"
                >
                  <LinkedinIcon />
                </a>
                <a href={member.email} className="ab-social-btn" title="Email">
                  <MailIcon />
                </a>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
