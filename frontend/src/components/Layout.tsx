import { Layout as AntLayout, Button, Typography } from "antd";
import {
  ExperimentOutlined,
  LogoutOutlined,
} from "@ant-design/icons";
import { Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const { Header, Content } = AntLayout;

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <AntLayout style={{ minHeight: "100vh" }}>
      <Header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "0 24px",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <ExperimentOutlined style={{ color: "#fff", fontSize: 20 }} />
          <Typography.Title
            level={4}
            style={{ color: "#fff", margin: 0, cursor: "pointer" }}
            onClick={() => navigate("/dashboard")}
          >
            A/B Testing System
          </Typography.Title>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <Typography.Text style={{ color: "rgba(255,255,255,0.8)" }}>
            {user?.email}
          </Typography.Text>
          <Button
            type="text"
            icon={<LogoutOutlined />}
            onClick={handleLogout}
            style={{ color: "rgba(255,255,255,0.8)" }}
          >
            Выйти
          </Button>
        </div>
      </Header>

      <Content style={{ padding: 24 }}>
        <Outlet />
      </Content>
    </AntLayout>
  );
}
