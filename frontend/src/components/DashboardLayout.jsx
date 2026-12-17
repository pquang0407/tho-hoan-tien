import { useEffect, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { auth } from "../firebase";
import { signOut } from "firebase/auth";
import "../assets/styles/DashboardLayout.css";

const navigation = [
    ["/", "Trang chủ", "M3 10 12 3l9 7v10H15v-7H9v7H3Z"],
    ["/dashboard", "Tạo link", "M10 13a5 5 0 0 0 7 .1l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7-.1l-3 3a5 5 0 0 0 7 7l2-2"],
    ["/history", "Đơn hàng", "M4 7h16l1 14H3ZM8 9V6a4 4 0 0 1 8 0v3"],
    ["/wallet", "Ví của tôi", "M20 7H5a2 2 0 0 1 0-4h13v4M3 5v13a2 2 0 0 0 2 2h15V7M21 11h-5a2 2 0 0 0 0 4h5Z"],
];

const DashboardLayout = ({ children, user }) => {
    const location = useLocation();
    const navigate = useNavigate();
    const [isCollapsed, setIsCollapsed] = useState(
        window.innerWidth > 900
    );
    const [showUserMenu, setShowUserMenu] = useState(false);

    useEffect(() => {
        const resize = () => {
            if (window.innerWidth <= 900) {
                setIsCollapsed(false);
            }
        };

        resize();

        window.addEventListener("resize", resize);

        return () => window.removeEventListener("resize", resize);
    }, []);
    useEffect(() => {
        setShowUserMenu(false);
        window.scrollTo(0, 0);
    }, [location.pathname]);

    const handleLogout = async () => {
        try {
            await signOut(auth);
            navigate("/");
        } catch (err) {
            console.error(err);
            alert("Đăng xuất thất bại!");
        }
    };

    return (
        <div className="layout-container">
            {/* --- SIDEBAR --- */}
            <aside className={`sidebar ${isCollapsed ? "collapsed" : ""}`}>

                <button
                    className="toggle-btn"
                    onClick={() => setIsCollapsed(!isCollapsed)}
                    title={isCollapsed ? "Mở rộng" : "Thu gọn"}
                >
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <line x1="3" y1="12" x2="21" y2="12"></line>
                        <line x1="3" y1="6" x2="21" y2="6"></line>
                        <line x1="3" y1="18" x2="21" y2="18"></line>
                    </svg>
                </button>

                <div className="sidebar-logo" onClick={() => navigate("/")}>
                    <span className="logo-emoji">🐰</span>
                    <h2 className="logo-text">Thỏ Săn Deal</h2>
                </div>

                {/* Profile hiển thị linh hoạt tùy trạng thái đăng nhập */}
                <div className="sidebar-user">
                    <div className="user-avatar-wrap">
                        {user?.photoURL ? (
                            <img src={user.photoURL} alt="Avatar" />
                        ) : (
                            <div className="avatar-placeholder">
                                {user?.email ? user.email.charAt(0).toUpperCase() : "👤"}
                            </div>
                        )}
                    </div>
                    <div className="user-info">
                        <strong>{user?.displayName || (user ? "Thỏ Mới" : "Khách")}</strong>
                        <span className="user-badge" style={{ backgroundColor: user ? 'var(--primary-color)' : '#94a3b8' }}>
                            {user ? "Thành viên" : "Chưa đăng nhập"}
                        </span>
                    </div>
                </div>

                <nav className="sidebar-nav" aria-label="Điều hướng chính">
                    {navigation.map(([path, label, icon]) => (
                        <NavLink key={path} to={path} end className="nav-item" aria-label={label}>
                            <svg aria-hidden="true" width="23" height="23" viewBox="0 0 24 24"
                                fill="none" stroke="currentColor" strokeWidth="1.9"
                                strokeLinecap="round" strokeLinejoin="round">
                                <path d={icon} />
                            </svg>
                            <span className="nav-text">{label}</span>
                        </NavLink>
                    ))}
                </nav>

                <div className="sidebar-footer">
                    {user ? (
                        <button className="btn-logout" onClick={handleLogout}>
                            <span className="nav-icon">🚪</span>
                            <span className="nav-text">Đăng Xuất</span>
                        </button>
                    ) : (
                        <button
                            className="btn-logout"
                            style={{ color: 'var(--primary-color)', borderColor: '#fecdd3' }}
                            onClick={() => navigate("/login")}
                        >
                            <span className="nav-icon">🔑</span>
                            <span className="nav-text">Đăng Nhập</span>
                        </button>
                    )}
                </div>
            </aside>

            {/* --- MAIN CONTENT --- */}
            <main className="main-content">
                {/* Mobile Top Header */}
                <div className="mobile-top-header">
                    <div className="mobile-logo">
                        <span className="logo-emoji">🐰</span>
                        <strong>Thỏ Săn Deal</strong>
                    </div>
                    <button
                        aria-label={user ? "Tài khoản" : "Đăng nhập"}
                        aria-expanded={user ? showUserMenu : undefined}
                        className={user ? "mobile-avatar" : "mobile-sign-in"}
                        onClick={() => {
                            if (user) {
                                setShowUserMenu(!showUserMenu);
                            } else {
                                navigate("/login");
                            }
                        }}
                    >
                        {!user ? "Đăng nhập" : user.photoURL ? (
                            <img src={user.photoURL} alt="" />
                        ) : (
                            <span className="avatar-placeholder" style={{ background: user ? 'var(--primary-color)' : '#94a3b8' }}>
                                {user?.email ? user.email.charAt(0).toUpperCase() : "👤"}
                            </span>
                        )}
                    </button>
                    {showUserMenu && user && (
                        <div className="mobile-user-menu">
                            <div className="mobile-user-email">
                                {user.email}
                            </div>

                            <button
                                className="mobile-menu-btn"
                                onClick={handleLogout}
                            >
                                🚪 Đăng xuất
                            </button>
                        </div>
                    )}
                </div>

                {children}
            </main>
        </div>
    );
};

export default DashboardLayout;