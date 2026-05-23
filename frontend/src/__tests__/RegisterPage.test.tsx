import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { BrowserRouter } from "react-router";

const mockRegister = vi.fn();
const mockNavigate = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    register: mockRegister,
    isAuthenticated: false,
    user: null,
    login: vi.fn(),
    logout: vi.fn(),
  }),
}));
vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

describe("RegisterPage", () => {
  it("renders email, password, and confirm fields", async () => {
    const { RegisterPage } = await import("../pages/RegisterPage");
    render(
      <BrowserRouter>
        <RegisterPage />
      </BrowserRouter>,
    );
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^password$/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/confirm password/i)).toBeInTheDocument();
  });

  it("shows error when passwords do not match", async () => {
    const { RegisterPage } = await import("../pages/RegisterPage");
    render(
      <BrowserRouter>
        <RegisterPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "new@test.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "mismatch");
    await user.click(screen.getByRole("button", { name: /sign up/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/match/i);
    expect(mockRegister).not.toHaveBeenCalled();
  });

  it("calls register with matching passwords", async () => {
    mockRegister.mockResolvedValue(undefined);
    const { RegisterPage } = await import("../pages/RegisterPage");
    render(
      <BrowserRouter>
        <RegisterPage />
      </BrowserRouter>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/email/i), "new@test.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "password123");
    await user.click(screen.getByRole("button", { name: /sign up/i }));

    expect(mockRegister).toHaveBeenCalledWith("new@test.com", "password123");
  });
});
