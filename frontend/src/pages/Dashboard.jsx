import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import '../assets/styles/Dashboard.css';
import FloatingCarrots from "../components/FloatingCarrots";

// Beautiful SVG Icons
const BackIcon = () => (
    <svg className="btn-icon-svg" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" d="M10 19l-7-7m0 0l7-7m-7 7h18"></path>
    </svg>
);

const ClipboardIcon = () => (
    <svg className="paste-icon-svg" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"></path>
    </svg>
);

const CheckCircleIcon = () => (
    <svg className="success-icon-svg" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
    </svg>
);

const WarningIcon = () => (
    <svg className="warning-icon-svg" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"></path>
    </svg>
);

const Dashboard = ({ user }) => {
    const navigate = useNavigate();

    const [activeTab, setActiveTab] = useState("shopee");
    const [linkInput, setLinkInput] = useState("");
    const [isConverting, setIsConverting] = useState(false);
    const [showResult, setShowResult] = useState(false);
    const [result, setResult] = useState(null);
    const [error, setError] = useState("");

    if (!user) {
        navigate("/login");
        return null;
    }

    const handleConvert = async () => {
        if (!linkInput) return;

        setIsConverting(true);
        setShowResult(false);
        setError("");

        try {
            const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
            const res = await fetch(
                `${API}/api/convert`,
                {
                    method: "POST",
                    headers: {
                        Authorization: `Bearer ${await user.getIdToken()}`,
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        user_email: user.email,
                        original_url: linkInput,
                        platform: activeTab,
                    }),
                }
            );

            const data = await res.json();

            if (!res.ok) {
                throw new Error(data.detail || "Có lỗi xảy ra");
            }

            setResult(data);
            setShowResult(true);
        } catch (err) {
            console.error(err);

            if (err.message === "Failed to fetch") {
                setError("Hệ thống không phản hồi. Vui lòng kiểm tra lại liên kết sản phẩm.");
            } else {
                setError(`${err.message}`);
            }
        } finally {
            setIsConverting(false);
        }
    };

    return (
        <div className="dashboard-container">
            {/* Header Navigation */}
            <div className="dashboard-header">
                <div className="dashboard-header-left">
                    <button
                        className="btn-back bubbly-hover"
                        onClick={() => navigate("/")}
                    >
                        <BackIcon />
                        <span>Trang Chủ</span>
                    </button>
                </div>
                <h1 className="page-title-main">Tạo link săn deal</h1>
            </div>

            {/* Inspirational Quote Card */}
            <div className="quote-box">
                <p>“Vẫn mua sắm trên các sàn bạn thích, chỉ thêm một bước nhỏ qua Thỏ Săn Deal để rinh về mã giảm giá & quà tặng hấp dẫn từ mỗi đơn hàng.”</p>
                <span className="quote-author">Thỏ Săn Deal 🐰</span>
            </div>

            {/* Platform Selection Tabs */}
            <div className="platform-tabs">
                <button
                    className={`tab-btn ${activeTab === 'shopee' ? 'active' : ''}`}
                    aria-pressed={activeTab === 'shopee'}
                    disabled={isConverting}
                    onClick={() => { setActiveTab('shopee'); setShowResult(false); setError(''); }}
                >
                    <span className="tab-icon">🛍️</span> Shopee
                </button>
                <button
                    className={`tab-btn ${activeTab === 'lazada' ? 'active' : ''}`}
                    aria-pressed={activeTab === 'lazada'}
                    disabled={isConverting}
                    onClick={() => { setActiveTab('lazada'); setShowResult(false); setError(''); }}
                >
                    <span className="tab-icon">💙</span> Lazada
                </button>
                <button
                    className={`tab-btn ${activeTab === 'tiktok' ? 'active' : ''}`}
                    aria-pressed={activeTab === 'tiktok'}
                    disabled={isConverting}
                    onClick={() => { setActiveTab('tiktok'); setShowResult(false); setError(''); }}
                >
                    <span className="tab-icon">🎵</span> TikTok Shop
                    <span className="beta-tag-new">HOT</span>
                </button>
            </div>

            {/* Input Conversion Box */}
            <div className="converter-box">
                <label htmlFor="product-url" className="converter-input-label">Dán link sản phẩm</label>
                <div className="input-wrapper">
                    <ClipboardIcon />
                    <input
                        id="product-url"
                        maxLength={4096}
                        inputMode="url"
                        autoCapitalize="none"
                        spellCheck={false}
                        type="text"
                        placeholder={
                            activeTab === "shopee"
                                ? "https://shopee.vn/product-name.i.12345..."
                                : activeTab === "lazada"
                                    ? "https://www.lazada.vn/products/name-i12345..."
                                    : "https://shop.tiktok.com/view/product/1234567..."
                        }
                        value={linkInput}
                        onChange={(e) => setLinkInput(e.target.value)}
                    />
                    {linkInput && (
                        <button aria-label="Xóa link" className="clear-btn" onClick={() => setLinkInput('')}>✕</button>
                    )}
                    <button
                        className={`btn-convert ${isConverting ? 'loading' : ''}`}
                        onClick={handleConvert}
                        disabled={isConverting || !linkInput}
                    >
                        {isConverting ? 'Thỏ đang nhai link...' : '✨ Tạo link săn deal'}
                    </button>
                </div>
            </div>

            {/* Error Notification Alert */}
            {error && (
                <div className="error-box slide-up">
                    <WarningIcon />
                    <span>🐰 Ôi! {error}</span>
                </div>
            )}

            {/* Result Showcase Card */}
            {showResult && result && (
                <div className="result-area slide-up">
                    <div className="result-header">
                        <h3>Liên kết của bạn đã sẵn sàng! 🎉</h3>
                    </div>

                    <div className="result-card">
                        <div className="success-status">
                            <CheckCircleIcon />
                            <span>ĐÃ GẮN MÃ ƯU ĐÃI THÀNH CÔNG</span>
                        </div>

                        <div className="product-info">
                            <img
                                src={result.product.image}
                                alt={result.product.name}
                                className="product-img"
                                referrerPolicy="no-referrer"
                            />
                            <div className="product-details">
                                <h4 className="product-details-title">{result.product.name}</h4>
                            </div>
                        </div>

                        {/* Cashback Estimation details */}
                        <div className="cashback-estimate">
                            <div className="estimate-left">
                                <span className="estimate-label">Ưu đãi tích lũy ước tính ⓘ</span>
                                {result.product.is_estimated_price ? (
                                    <>
                                        <div className="estimate-amount highlight-gradient-text">
                                            ≈ {Number(result.commission.cashback || 0).toLocaleString("vi-VN")} 🥕
                                        </div>
                                        <div className="original-price" style={{ color: "#e67e22", marginTop: "4px", fontSize: "0.85rem" }}>
                                            ⚠️ Tạm tính (Đơn hàng 150k). Ưu đãi thực tế tính trên đơn hàng thực mua.
                                        </div>
                                    </>
                                ) : (
                                    <>
                                        <div className="estimate-amount highlight-gradient-text">
                                            ≈ {Number(result.commission.cashback || 0).toLocaleString("vi-VN")} 🥕
                                        </div>
                                        <div className="original-price">
                                            Giá bán trên sàn: {Number(result.product.price || 0).toLocaleString("vi-VN")}đ
                                        </div>
                                    </>
                                )}
                            </div>
                        </div>

                        {/* Terms and conditions info */}
                        <div className="cashback-note">
                            <b>Lưu ý từ Thỏ Săn Deal 🐾</b>
                            <p>
                                Số điểm/ưu đãi bên trên là mức <strong>ước tính tối đa</strong>. Số điểm tích lũy thực tế nhận được có thể thay đổi tùy thuộc vào ngành hàng, ưu đãi của sàn, và việc bạn có áp dụng mã giảm giá khác lúc thanh toán hay không.
                            </p>
                        </div>

                        {/* Main Call to Action buttons */}
                        <a
                            href={result.links.short}
                            target="_blank"
                            rel="noreferrer noopener"
                            className="btn-open-link bubbly-hover"
                            style={{ display: "flex", justifyContent: "center", alignItems: "center", textDecoration: "none" }}
                        >
                            🛍️ Đi đến sàn chốt đơn ngay
                        </a>

                        <div className="action-footer">
                            <button
                                className="btn-secondary-action bubbly-hover"
                                onClick={() => {
                                    navigator.clipboard.writeText(result.links.short);
                                    alert("Đã sao chép link rút gọn thành công!");
                                }}
                            >
                                📋 Sao chép link
                            </button>
                            <button
                                className="btn-secondary-action bubbly-hover"
                                onClick={() => alert("QR Code đang được tạo, bạn chờ xíu nhé!")}
                            >
                                📱 Tạo mã QR
                            </button>
                        </div>
                    </div>
                </div>
            )}

            <FloatingCarrots />
        </div>
    );
};

export default Dashboard;
