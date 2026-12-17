import React, { useState, useEffect } from "react";
import "../assets/styles/Wallet.css";
import FloatingCarrots from "../components/FloatingCarrots";

// Elegant SVGs
const ArrowUpRightIcon = () => (
    <svg className="btn-icon-svg" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"></path>
    </svg>
);

const Wallet = ({ user }) => {
    const [loadError, setLoadError] = useState("");
    const [sending, setSending] = useState(false);
    const [balance, setBalance] = useState(0);
    const [pending, setPending] = useState(0);
    const [withdrawn, setWithdrawn] = useState(0);
    const [amount, setAmount] = useState("");
    const [bankName, setBankName] = useState("");
    const [accountNumber, setAccountNumber] = useState("");
    const [accountHolder, setAccountHolder] = useState("");

    const [withdrawHistory, setWithdrawHistory] = useState([]);

    const banks = [
        "Vietcombank", "Techcombank", "MB Bank", "BIDV", "VietinBank",
        "ACB", "VPBank", "Sacombank", "TPBank", "Momo"
    ];

    const fetchWallet = async () => {
        const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
        try {
            const res = await fetch(`${API}/api/user/wallet`, {
                headers: { Authorization: `Bearer ${await user.getIdToken()}` }
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Vui lòng thử lại sau.");
            setBalance(data.balance || 0);
            setPending(data.pending || 0);
            setWithdrawn(data.withdrawn || 0);
        } catch (err) {
            setLoadError(err.message);
            console.error("Lỗi ví:", err);
        }
    };

    const fetchHistory = async () => {
        const API = import.meta.env.VITE_API_URL || "http://localhost:8000";
        try {
            const res = await fetch(`${API}/api/user/withdrawals/history`, {
                headers: { Authorization: `Bearer ${await user.getIdToken()}` }
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Vui lòng thử lại sau.");
            if (data.success) {
                setWithdrawHistory(data.data || []);
            }
        } catch (err) {
            setLoadError(err.message);
            console.error("Lỗi lịch sử rút:", err);
        }
    };

    useEffect(() => {
        if (user?.email) {
            fetchWallet();
            fetchHistory();
        }
    }, [user]);

    const handleWithdraw = async () => {
        if (sending) return;
        const val = Number(amount);
        if (!amount || !Number.isSafeInteger(val)) return alert("Vui lòng nhập số Cà Rốt hợp lệ!");
        if (val < 30000) return alert("Số Cà Rốt quy đổi tối thiểu là 30.000 Cà Rốt");
        if (val > balance) return alert("Số dư Cà Rốt khả dụng không đủ. Vui lòng đợi các đơn hàng chờ duyệt được hoàn tất.");
        if (!bankName || !accountNumber || !accountHolder) return alert("Vui lòng điền đầy đủ thông tin nhận quà");

        const isConfirm = window.confirm(`Bạn có chắc chắn muốn quy đổi ${val.toLocaleString("vi-VN")} Cà Rốt sang voucher/quà nhận qua ${bankName} không?`);
        if (!isConfirm) return;

        setSending(true);

        const fullBankInfo = `${bankName} - STK/SĐT: ${accountNumber} - Người nhận: ${accountHolder}`;
        const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

        try {
            const res = await fetch(`${API}/api/withdrawals`, {
                method: "POST",
                headers: { Authorization: `Bearer ${await user.getIdToken()}`, 'Content-Type': 'application/json' },
                body: JSON.stringify({ user_email: user.email, amount: val, bank_info: fullBankInfo })
            });

            if (res.ok) {
                alert("Đã gửi yêu cầu quy đổi.");
                setAmount("");
                setAccountNumber("");
                setAccountHolder("");
                fetchWallet();
                fetchHistory();
            } else {
                const errorData = await res.json();
                alert(`Lỗi: ${errorData.detail}`);
            }
        } catch (error) {
            console.error(error);
            alert("Có lỗi xảy ra khi gửi yêu cầu.");
        } finally {
            setSending(false);
        }
    };

    const progress = Math.min((balance / 30000) * 100, 100);

    return (
        <div className="wallet-page fade-in">
            <h1 className="page-title">Ví Cà Rốt</h1>
            {loadError && <p role="alert">{loadError}</p>}

            {/* Stats Row Bento Card Container */}
            <div className="wallet-stats-grid">
                {/* Pending balance card */}
                <div className="wallet-stat-card card-pending">
                    <div className="stat-card-title">⏳ Đang chờ duyệt</div>
                    <h2 className="stat-card-value text-amber">{pending.toLocaleString("vi-VN")} 🥕</h2>
                    <p className="stat-card-desc">Cà Rốt tạm tính từ đơn hàng mới phát sinh. Chờ đối soát từ sàn TMĐT.</p>
                </div>

                {/* Available balance card */}
                <div className="wallet-stat-card card-available">
                    <div className="stat-card-title text-white-opacity">✅ Cà Rốt khả dụng</div>
                    <h2 className="stat-card-value text-white">{balance.toLocaleString("vi-VN")} 🥕</h2>
                    <div className="progress-bar-container-new">
                        <div className="progress-bar-fill-new" style={{ width: `${progress}%` }}></div>
                    </div>
                    <p className="stat-card-desc text-white-opacity-soft">
                        {balance < 30000 
                            ? `Cần thêm ${(30000 - balance).toLocaleString("vi-VN")} Cà Rốt nữa để đổi quà/voucher (Tối thiểu 30.000 Cà Rốt)` 
                            : "Đã đạt hạn mức tối thiểu! Bạn có thể gửi yêu cầu đổi quà/voucher ngay."}
                    </p>
                </div>

                {/* Total withdrawn card */}
                <div className="wallet-stat-card card-withdrawn">
                    <div className="stat-card-title">🎁 Tổng Cà Rốt đã đổi</div>
                    <h2 className="stat-card-value text-blue">{withdrawn.toLocaleString("vi-VN")} 🥕</h2>
                    <p className="stat-card-desc">Tổng số Cà Rốt tích lũy bạn đã thực hiện quy đổi thành công.</p>
                </div>
            </div>

            {/* Form Section Container */}
            <div className="wallet-grid-layout">
                <div className="withdrawal-form-card">
                    <h3 className="withdrawal-form-title">Tạo yêu cầu quy đổi voucher & quà</h3>
                    <div className="withdrawal-form-inputs">
                        <div className="form-group-item">
                            <label className="input-label-styled">Số Cà Rốt quy đổi</label>
                            <input 
                                type="number" 
                                placeholder="Tối thiểu 30.000"
                                value={amount} 
                                onChange={(e) => setAmount(e.target.value)} 
                                className="styled-input-field"
                            />
                        </div>
                        <div className="form-group-item">
                            <label className="input-label-styled">Hình thức nhận thưởng / quà</label>
                            <div className="select-wrapper-custom">
                                <select className="wallet-select" onChange={(e) => setBankName(e.target.value)} value={bankName}>
                                    <option value="">-- Chọn hình thức nhận thưởng --</option>
                                    {banks.map(b => <option key={b} value={b}>{b}</option>)}
                                </select>
                            </div>
                        </div>
                        <div className="form-group-item">
                            <label className="input-label-styled">Số tài khoản / SĐT nhận quà</label>
                            <input 
                                type="text" 
                                inputMode="numeric"
                                placeholder="Nhập số tài khoản / SĐT" 
                                value={accountNumber} 
                                onChange={(e) => setAccountNumber(e.target.value)} 
                                className="styled-input-field"
                            />
                        </div>
                        <div className="form-group-item">
                            <label className="input-label-styled">Tên người nhận quà</label>
                            <input 
                                type="text" 
                                placeholder="VIET HOA KHONG DAU (Ví dụ: NGUYEN VAN A)" 
                                value={accountHolder} 
                                onChange={(e) => setAccountHolder(e.target.value)} 
                                className="styled-input-field"
                            />
                        </div>
                    </div>
                    <button className="btn-bubbly-primary full-width-btn" disabled={sending} onClick={handleWithdraw}>
                        <ArrowUpRightIcon />
                        <span>Gửi yêu cầu quy đổi quà</span>
                    </button>
                </div>
            </div>

            {/* History Table Container */}
            <div className="wallet-history-section mt-40">
                <h3 className="history-section-title">📜 Lịch sử quy đổi voucher & quà</h3>
                <div className="history-table-wrapper-responsive">
                    <table className="premium-history-table">
                        <thead>
                            <tr>
                                <th>Thời gian</th>
                                <th>Số Cà Rốt đổi</th>
                                <th>Phương thức nhận</th>
                                <th>Trạng thái</th>
                            </tr>
                        </thead>
                        <tbody>
                            {withdrawHistory.map((w, i) => (
                                <tr key={i} className="history-table-row">
                                    <td data-label="Thời gian" className="time-col">{w.date}</td>
                                    <td data-label="Số Cà Rốt đổi" className="amount-col">{w.amount.toLocaleString("vi-VN")} 🥕</td>
                                    <td data-label="Phương thức nhận" className="bank-col">{w.bank}</td>
                                    <td data-label="Trạng thái">
                                        <span className={`status-badge ${w.status === 'pending' ? 'waiting' : w.status === 'approved' ? 'approved' : 'rejected'}`}>
                                            <span className="badge-glow-dot"></span>
                                            {w.status === "pending" && "Đang xử lý"}
                                            {w.status === "approved" && "Đã trao quà"}
                                            {w.status === "rejected" && "Bị từ chối"}
                                        </span>
                                    </td>
                                </tr>
                            ))}
                            {withdrawHistory.length === 0 && !loadError && (
                                <tr>
                                    <td colSpan="4" className="empty-history-cell">
                                        <div className="empty-history-view">
                                            <span className="empty-icon-bunny">🐰</span>
                                            <p>Bạn chưa có giao dịch rút tiền nào được tạo.</p>
                                        </div>
                                    </td>
                                </tr>
                            )}
                        </tbody>
                    </table>
                </div>
            </div>

            <FloatingCarrots />
        </div>
    );
};

export default Wallet;