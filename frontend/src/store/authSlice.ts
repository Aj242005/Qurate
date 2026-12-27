import { createSlice, createAsyncThunk, type PayloadAction } from '@reduxjs/toolkit';
import { apiLogin, apiSignUp, clearTokens, type LoginPayload, type SignUpPayload } from '@/lib/api';

// The Dec 2026 Qurate reset removed all server-side accounts and sessions.
const authGeneration = '2026-12-02-full-reset';
if (localStorage.getItem('qurate_auth_generation') !== authGeneration) {
  clearTokens();
  localStorage.removeItem('qurate_user');
  localStorage.setItem('qurate_auth_generation', authGeneration);
}

interface AuthUser {
  name: string;
  email: string;
  user_id: string;
}

interface AuthState {
  user: AuthUser | null;
  isAuthenticated: boolean;
  loading: boolean;
  error: string | null;
}

type AuthResponse = {
  detail?: string;
  status?: number;
  message?: string;
  anotherValid?: unknown;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function readStoredUser(): AuthUser | null {
  try {
    const value: unknown = JSON.parse(localStorage.getItem('qurate_user') || 'null');
    if (!isRecord(value) || typeof value.email !== 'string') return null;
    return {
      name: typeof value.name === 'string' ? value.name : '',
      email: value.email,
      user_id: typeof value.user_id === 'string' ? value.user_id : '',
    };
  } catch {
    localStorage.removeItem('qurate_user');
    return null;
  }
}

function messageFor(data: AuthResponse, fallback: string) {
  if (typeof data.detail === 'string') return data.detail;
  if (data.status === 401) return 'The email or password is incorrect.';
  if (data.status === 409) return 'An account already exists with that email or phone number.';
  if (data.status === 422) return 'Please check the information and try again.';
  return data.message || fallback;
}

const initialState: AuthState = {
  user: readStoredUser(),
  isAuthenticated: Boolean(localStorage.getItem('accessToken') && localStorage.getItem('refreshToken')),
  loading: false,
  error: null,
};

export const loginUser = createAsyncThunk(
  'auth/login',
  async (payload: LoginPayload, { rejectWithValue }) => {
    try {
      const res = await apiLogin(payload);
      const data = res.data as AuthResponse;
      if (res.ok && data.status === 200 && isRecord(data.anotherValid) && isRecord(data.anotherValid.user)) {
        const user = data.anotherValid.user;
        return {
          user: {
            name: typeof user.name === 'string' ? user.name : '',
            email: typeof user.email === 'string' ? user.email : payload.email,
            user_id: typeof user.user_id === 'string' ? user.user_id : '',
          },
        };
      }
      return rejectWithValue(messageFor(data, 'Sign in could not be completed. Please try again.'));
    } catch {
      return rejectWithValue('Could not reach Qurate. Check your connection and try again.');
    }
  }
);

export const signUpUser = createAsyncThunk(
  'auth/signUp',
  async (payload: SignUpPayload, { rejectWithValue }) => {
    try {
      const res = await apiSignUp(payload);
      const data = res.data as AuthResponse;
      if (res.ok && (data.status === 201 || data.status === 200)) {
        return { name: payload.name, email: payload.email };
      }
      return rejectWithValue(messageFor(data, 'Your account could not be created. Please try again.'));
    } catch {
      return rejectWithValue('Could not reach Qurate. Check your connection and try again.');
    }
  }
);

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    logout(state) {
      state.user = null;
      state.isAuthenticated = false;
      state.error = null;
      clearTokens();
      localStorage.removeItem('qurate_user');
    },
    setUser(state, action: PayloadAction<AuthUser>) {
      state.user = action.payload;
      state.isAuthenticated = true;
      localStorage.setItem('qurate_user', JSON.stringify(action.payload));
    },
    clearError(state) {
      state.error = null;
    },
    setAuthError(state, action: PayloadAction<string>) {
      state.loading = false;
      state.error = action.payload;
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(loginUser.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(loginUser.fulfilled, (state, action) => {
        state.loading = false;
        state.isAuthenticated = true;
        state.user = action.payload.user;
        localStorage.setItem('qurate_user', JSON.stringify(state.user));
      })
      .addCase(loginUser.rejected, (state, action) => {
        state.loading = false;
        state.error = typeof action.payload === 'string' ? action.payload : action.error.message || 'Sign in failed.';
      })
      .addCase(signUpUser.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(signUpUser.fulfilled, (state) => {
        state.loading = false;
        state.error = null;
      })
      .addCase(signUpUser.rejected, (state, action) => {
        state.loading = false;
        state.error = typeof action.payload === 'string' ? action.payload : action.error.message || 'Sign up failed.';
      });
  },
});

export const { logout, setUser, clearError, setAuthError } = authSlice.actions;
export default authSlice.reducer;
