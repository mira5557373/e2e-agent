import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { BrowserRouter } from "react-router";

const mockLogin = vi.fn();
const mockNavigate = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    login: mockLogin,
    isAuthenticated: false,
    user: null,
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));
vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

describe("LoginPage", () => {
  it("renders email and password fields", async () => {
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /log in/i })).toBeInTheDocument();
  });

  it("calls login on submit", async () => {
    mockLogin.mockResolvedValue(undefined);
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "test@test.com");
    await user.type(screen.getByLabelText(/password/i), "password123");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(mockLogin).toHaveBeenCalledWith("test@test.com", "password123");
  });

  it("shows error on failed login", async () => {
    mockLogin.mockRejectedValue(new Error("invalid credentials"));
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "bad@test.com");
    await user.type(screen.getByLabelText(/password/i), "wrong");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("has link to register page", async () => {
    const { LoginPage } = await import("../pages/LoginPage");
    render(
      <BrowserRouter>
        <LoginPage />
      </BrowserRouter>,
    );
    expect(screen.getByRole("link", { name: /sign up/i })).toHaveAttribute(
      "href",
      "/register",
    );
  });
});
