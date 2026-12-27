import {
  ChevronRightIcon,
  GithubIcon,
  GraduationCapIcon,
  LinkedinIcon,
  MailIcon,
  MapPinIcon,
  PhoneIcon,
  PlayIcon,
  RadioIcon,
  SparklesIcon,
} from "../components/Icons";
import "../styles/LandingPage.css";

const technologiesRow1 = [
  {
    name: "Raspberry Pi 4",
    bg: "#C51A4A",
    textColor: "#fff",
    logo: "https://upload.wikimedia.org/wikipedia/en/c/cb/Raspberry_Pi_Logo.svg",
    link: "https://www.raspberrypi.com/",
  },
  {
    name: "MediaPipe Hands",
    bg: "#fff",
    textColor: "#111",
    border: "1px solid #ddd",
    logo: "https://cdn.brandfetch.io/idL_Jl2SZd/theme/dark/logo.svg?c=1bxid64Mup7aczewSAYMX&t=1670440040290",
    link: "https://developers.google.com/mediapipe",
  },
  {
    name: "TensorFlow Lite",
    bg: "#FF6F00",
    textColor: "#fff",
    logo: "https://upload.wikimedia.org/wikipedia/commons/2/2d/Tensorflow_logo.svg",
    link: "https://www.tensorflow.org/lite",
  },
  {
    name: "Python",
    bg: "#fff",
    textColor: "#111",
    border: "1px solid #ddd",
    logo: "https://upload.wikimedia.org/wikipedia/commons/c/c3/Python-logo-notext.svg",
    link: "https://www.python.org/",
  },
];

const technologiesRow2 = [
  {
    name: "FastAPI",
    bg: "#fff",
    textColor: "#059669",
    border: "1px solid #ddd",
    logo: "https://fastapi.tiangolo.com/img/logo-margin/logo-teal.png",
    link: "https://fastapi.tiangolo.com/",
  },
  {
    name: "SQLite WAL",
    bg: "#fff",
    textColor: "#003B57",
    border: "1px solid #ddd",
    logo: "https://upload.wikimedia.org/wikipedia/commons/3/38/SQLite370.svg",
    link: "https://www.sqlite.org/wal.html",
  },
  {
    name: "React JS",
    bg: "#20232a",
    textColor: "#61dafb",
    logo: "https://upload.wikimedia.org/wikipedia/commons/a/a7/React-icon.svg",
    link: "https://react.dev/",
  },
  {
    name: "Vite JS",
    bg: "#fff",
    textColor: "#646cff",
    border: "1px solid #ddd",
    logo: "https://vitejs.dev/logo.svg",
    link: "https://vitejs.dev/",
  },
  {
    name: "Docker",
    bg: "#fff",
    textColor: "#2496ED",
    border: "1px solid #ddd",
    logo: "https://www.docker.com/wp-content/uploads/2022/03/Moby-logo.png",
    link: "https://www.docker.com/",
  },
];

const team = [
  {
    name: "Firli Hanifurahman",
    role: "Developer",
    photo: "/assets/Ireng.png",
    github: "https://github.com/Firli-stack",
    linkedin: "https://www.linkedin.com/in/firli-hanifurahman/",
    email: "mailto:firlihanifurahman753@Gmail.com",
  },
  {
    name: "Marsel V.P Naibaho",
    role: "Developer",
    photo: "/assets/Ireng2.png",
    github: "https://github.com/tamanaibaho",
    linkedin:
      "https://www.linkedin.com/in/marsel-naibaho-648a70333?utm_source=share&utm_campaign=share_via&utm_content=profile&utm_medium=android_app",
    email: "mailto:marselvicentiuspaltakmanaibaho@Gmail.com",
  },
];

export function Landing({ onStart, onAdmin, onAbout }) {
  return (
    <div className="bc-root">
      <header className="bc-header">
        <div className="bc-logo-mark">
          <img
            src="/assets/Bridge.png"
            alt="BridgeCom Logo"
            style={{
              width: 70,
              height: 70,
              objectFit: "cover",
              borderRadius: "50%",
            }}
          />
        </div>
        <div className="bc-header-nav">
          <button className="bc-nav-btn" onClick={onAbout}>
            Tentang Kami
          </button>
          <button className="bc-admin-btn" onClick={onAdmin}>
            Login sebagai Admin
          </button>
        </div>
      </header>

      <section className="bc-hero">
        <div className="bc-hero-top">
          <div className="bc-hero-logo-frame">
            <img src="/assets/Bridge.png" alt="BridgeCom Official Emblem" />
          </div>

          <div className="bc-hero-title-group">
            <div className="bc-hero-badge">
              <SparklesIcon size={16} /> Sistem Cerdas Penerjemah BISINDO
            </div>
            <h1 className="bc-hero-title">
              Bangun Sistem Pembelajaran Inklusif Dengan BridgeCom
            </h1>
          </div>
        </div>

        <div className="bc-hero-bottom">
          <p className="bc-hero-desc">
            BridgeCom menghadirkan sistem penerjemah bahasa isyarat berbasis
            Internet of Things (IoT) yang dirancang untuk mendukung proses
            pembelajaran inklusif, khususnya di lingkungan Kampus. Sistem ini
            membantu mahasiswa memahami komunikasi dari mahasiswa berkebutuhan
            khusus, serta memudahkan dosen dalam menyampaikan materi secara
            lebih inklusif.
          </p>

          <div className="bc-hero-footer-row">
            <div className="bc-hero-features">
              <div className="bc-hero-feat-item">
                <SparklesIcon size={16} /> Real-time AI Vision
              </div>
              <div className="bc-hero-feat-item">
                <RadioIcon size={16} /> Edge IoT Connected
              </div>
              <div className="bc-hero-feat-item">
                <GraduationCapIcon size={16} /> Inovasi Polibatam
              </div>
            </div>

            <button className="bc-cta" onClick={onStart}>
              <PlayIcon />
              Mulai Sekarang
            </button>
          </div>
        </div>
      </section>

      <section className="bc-tech-wrap">
        <div className="bc-tech-box">
          <h2
            style={{
              fontWeight: 700,
              fontSize: 36,
              letterSpacing: 0.4,
              textAlign: "center",
              marginBottom: 20,
            }}
          >
            Teknologi yang kami gunakan
          </h2>

          <div className="bc-marquee-track-left">
            {[...technologiesRow1, ...technologiesRow1].map((tech, index) => (
              <a
                key={`row1-${tech.name}-${index}`}
                href={tech.link}
                target="_blank"
                rel="noopener noreferrer"
                className="bc-marquee-card"
                style={{
                  background: tech.bg,
                  color: tech.textColor,
                  border: tech.border || "none",
                }}
              >
                <img src={tech.logo} alt={tech.name} />
                <span className="bc-tech-name" style={{ color: tech.textColor }}>
                  {tech.name}
                </span>
              </a>
            ))}
          </div>

          <div className="bc-marquee-track-right" style={{ marginTop: 16 }}>
            {[...technologiesRow2, ...technologiesRow2].map((tech, index) => (
              <a
                key={`row2-${tech.name}-${index}`}
                href={tech.link}
                target="_blank"
                rel="noopener noreferrer"
                className="bc-marquee-card"
                style={{
                  background: tech.bg,
                  color: tech.textColor,
                  border: tech.border || "none",
                }}
              >
                <img src={tech.logo} alt={tech.name} />
                <span className="bc-tech-name" style={{ color: tech.textColor }}>
                  {tech.name}
                </span>
              </a>
            ))}
          </div>
        </div>
      </section>

      <section className="bc-team-wrap">
        <h2
          style={{
            fontWeight: 700,
            fontSize: 36,
            letterSpacing: 0.4,
            textAlign: "center",
            marginBottom: 40,
          }}
        >
          Tim Pengembang
        </h2>
        <div className="bc-team-grid">
          {team.map((member) => (
            <div key={member.name} className="bc-team-card">
              <div className="bc-avatar">
                <img
                  src={member.photo}
                  alt={member.name}
                  onError={(e) => {
                    e.target.src =
                      "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 160 160'%3E%3Ccircle cx='80' cy='58' r='38' fill='%2390CAF9'/%3E%3Cellipse cx='80' cy='148' rx='60' ry='36' fill='%2390CAF9'/%3E%3C/svg%3E";
                  }}
                />
              </div>
              <span
                style={{
                  fontWeight: 700,
                  fontSize: 22,
                  letterSpacing: 0.4,
                  marginBottom: 4,
                }}
              >
                {member.name}
              </span>
              <span style={{ fontSize: 14, color: "#444", marginBottom: 18 }}>
                {member.role}
              </span>
              <div style={{ display: "flex", gap: 10 }}>
                <a
                  href={member.github}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="bc-social-btn"
                  title="GitHub"
                >
                  <GithubIcon />
                </a>
                <a
                  href={member.linkedin}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="bc-social-btn"
                  title="LinkedIn"
                >
                  <LinkedinIcon />
                </a>
                <a href={member.email} className="bc-social-btn" title="Email">
                  <MailIcon />
                </a>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="bc-vm-wrap">
        <div className="bc-vm-grid">
          <div>
            <h2
              style={{
                fontWeight: 700,
                fontSize: 32,
                letterSpacing: 1,
                marginBottom: 16,
              }}
            >
              Visi
            </h2>
            <p
              style={{
                fontWeight: 700,
                fontSize: 28,
                lineHeight: "42px",
                letterSpacing: 1,
              }}
            >
              Membantu Mahasiswa Inklusif
            </p>
          </div>
          <div>
            <h2
              style={{
                fontWeight: 700,
                fontSize: 32,
                letterSpacing: 1,
                marginBottom: 16,
              }}
            >
              Misi
            </h2>
            <p
              style={{
                fontWeight: 700,
                fontSize: 28,
                lineHeight: "42px",
                letterSpacing: 1,
              }}
            >
              Membantu interaksi yang efektif antara mahasiswa dan dosen dalam
              lingkungan kampus
            </p>
          </div>
        </div>
      </section>

      <footer className="bc-footer">
        <div className="bc-footer-grid">
          <div>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                marginBottom: 16,
              }}
            >
              <div
                style={{
                  width: 200,
                  height: 200,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <img
                  src="/assets/Bridge.png"
                  alt="BridgeCom Logo"
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "contain",
                  }}
                />
              </div>
            </div>
            <p style={{ fontSize: 14, lineHeight: "28px", letterSpacing: 0.4 }}>
              © 2026 BridgeCom. All rights reserved.
              <br />
              Mendukung pembelajaran inklusif melalui teknologi penerjemah
              bahasa isyarat berbasis IoT di Polibatam.
            </p>
          </div>

          <div>
            <h3 style={{ fontWeight: 600, fontSize: 17, marginBottom: 20 }}>
              Hubungi Kami
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  gap: 10,
                  fontSize: 14,
                }}
              >
                <div style={{ marginTop: 2 }}>
                  <PhoneIcon />
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                  <span>+6295-6118-81808</span>
                  <span>+62821-7025-1116</span>
                </div>
              </div>
              <div style={{ fontSize: 12, opacity: 0.75, paddingLeft: 28 }}>
                Customer Support: 09.00 – 17.00 WIB
              </div>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  fontSize: 14,
                }}
              >
                <MailIcon /> <span>bridgecom@polibatam.ac.id</span>
              </div>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  fontSize: 14,
                }}
              >
                <MapPinIcon /> <span>Politeknik Negeri Batam</span>
              </div>
            </div>
          </div>

          <div>
            <h3 style={{ fontWeight: 600, fontSize: 17, marginBottom: 20 }}>
              Tautan Cepat
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <button className="bc-footer-link" onClick={onStart}>
                <ChevronRightIcon /> Mulai Menggunakan
              </button>
              <button className="bc-footer-link" onClick={onAbout}>
                <ChevronRightIcon /> Tentang Kami
              </button>
            </div>
          </div>
        </div>

        <div className="bc-divider">
          Dikembangkan untuk mendukung pendidikan inklusif di Indonesia
        </div>
      </footer>
    </div>
  );
}
