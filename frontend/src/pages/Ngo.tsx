import { useState, useEffect, useCallback } from 'react';
import {
  Package,
  Truck,
  CheckCircle,
  XCircle,
  Loader2,
  MapPin,
  Clock,
  ShieldAlert,
} from 'lucide-react';
import { foodPosts, claims, distribution } from '../api/client';
import type { FoodPost, Claim } from '../api/client';
import { useAuth } from '../context/AuthContext';

const STATUS_LABEL: Record<string, string> = {
  claimed: 'Claimed – go pick up',
  picked: 'Picked – mark distribution',
  distributed: 'Distributed',
  cancelled: 'Cancelled',
};

// Chennai city centre, used if the browser denies location access.
const DEFAULT_LOCATION = { lat: 13.0827, lng: 80.2707 };

function getPost(claim: Claim): FoodPost | null {
  const fp = claim.food_posts;
  if (Array.isArray(fp) && fp.length) return fp[0];
  if (fp && typeof fp === 'object' && 'id' in fp) return fp as FoodPost;
  return null;
}

export default function Ngo() {
  const { user } = useAuth();
  const [nearby, setNearby] = useState<FoodPost[]>([]);
  const [myClaims, setMyClaims] = useState<Claim[]>([]);
  const [loadingNearby, setLoadingNearby] = useState(true);
  const [loadingClaims, setLoadingClaims] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [actioning, setActioning] = useState<string | null>(null);
  const [location, setLocation] = useState(DEFAULT_LOCATION);

  // Pickup verification: the NGO enters the code the donor reads out at handover
  const [otpClaimId, setOtpClaimId] = useState<string | null>(null);
  const [otpValue, setOtpValue] = useState('');

  // Distribution form
  const [distributeClaimId, setDistributeClaimId] = useState<string | null>(null);
  const [locationText, setLocationText] = useState('');
  const [peopleFed, setPeopleFed] = useState('');
  const [impactNote, setImpactNote] = useState('');

  const loadNearby = useCallback((lat: number, lng: number) => {
    setLoadingNearby(true);
    foodPosts
      .nearby(lat, lng)
      .then(setNearby)
      .catch((e) => setError(e.message))
      .finally(() => setLoadingNearby(false));
  }, []);

  const loadClaims = useCallback(() => {
    setLoadingClaims(true);
    claims
      .my()
      .then(setMyClaims)
      .catch((e) => setError(e.message))
      .finally(() => setLoadingClaims(false));
  }, []);

  useEffect(() => {
    loadClaims();
    if (!navigator.geolocation) {
      loadNearby(DEFAULT_LOCATION.lat, DEFAULT_LOCATION.lng);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const here = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setLocation(here);
        loadNearby(here.lat, here.lng);
      },
      () => loadNearby(DEFAULT_LOCATION.lat, DEFAULT_LOCATION.lng),
      { timeout: 5000 }
    );
  }, [loadClaims, loadNearby]);

  function run(id: string, action: () => Promise<unknown>, after?: () => void) {
    setError('');
    setNotice('');
    setActioning(id);
    action()
      .then(() => after?.())
      .catch((e) => setError(e.message))
      .finally(() => setActioning(null));
  }

  function handleClaim(postId: string) {
    run(postId, () => claims.claim(postId), () => {
      loadNearby(location.lat, location.lng);
      loadClaims();
    });
  }

  function handleCancel(claimId: string) {
    run(claimId, () => claims.cancel(claimId), () => {
      loadClaims();
      loadNearby(location.lat, location.lng);
    });
  }

  function handleStartPickup(claimId: string) {
    run(claimId, () => claims.pickup(claimId), () => {
      setOtpClaimId(claimId);
      setOtpValue('');
      setNotice('Ask the donor for the 6-digit pickup code shown on their dashboard.');
    });
  }

  function handleVerifyOtp() {
    if (!otpClaimId) return;
    const id = otpClaimId;
    run(id, () => claims.verify(id, otpValue.trim()), () => {
      setOtpClaimId(null);
      setOtpValue('');
      setNotice('Pickup verified.');
      loadClaims();
    });
  }

  function openDistribute(claimId: string) {
    setDistributeClaimId(claimId);
    setLocationText('');
    setPeopleFed('');
    setImpactNote('');
  }

  function handleDistributeSubmit() {
    const num = Number(peopleFed);
    if (!distributeClaimId || !locationText.trim() || !Number.isInteger(num) || num < 1) {
      setError('Enter a distribution location and a valid number of people fed');
      return;
    }
    const id = distributeClaimId;
    run(
      id,
      () =>
        distribution.distribute(id, {
          distribution_location: locationText.trim(),
          people_fed: num,
          impact_note: impactNote.trim() || undefined,
        }),
      () => {
        setDistributeClaimId(null);
        loadClaims();
      }
    );
  }

  return (
    <div className="container">
      <h1 className="page-title">NGO Dashboard</h1>
      {user?.verified === false && (
        <p className="error-msg">
          <ShieldAlert size={16} /> Your NGO is awaiting admin approval. You can browse food, but
          claiming is enabled once an admin verifies your account.
        </p>
      )}
      {error && <p className="error-msg">{error}</p>}
      {notice && <p className="success-msg">{notice}</p>}

      <section className="ngo-section">
        <h2>Available food near you</h2>
        {loadingNearby ? (
          <p className="loading-msg"><Loader2 size={24} className="spin" /> Loading…</p>
        ) : nearby.length === 0 ? (
          <div className="empty-state card">
            <Package size={40} />
            <p>No available posts nearby right now. Check back later.</p>
          </div>
        ) : (
          <ul className="post-list">
            {nearby.map((post) => (
              <li key={post.id} className="card post-card">
                <div className="post-meta">
                  <span className="post-expiry">
                    <Clock size={14} /> Expires {new Date(post.expiry_time).toLocaleString()}
                  </span>
                </div>
                <h3>{post.food_type}</h3>
                <p className="post-quantity">{post.quantity}</p>
                {post.distance_km != null && (
                  <p className="post-location">
                    <MapPin size={14} /> {post.distance_km} km away
                  </p>
                )}
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => handleClaim(post.id)}
                  disabled={actioning === post.id}
                >
                  {actioning === post.id ? <Loader2 size={16} className="spin" /> : 'Claim'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="ngo-section">
        <h2>My claims</h2>
        {loadingClaims ? (
          <p className="loading-msg"><Loader2 size={24} className="spin" /> Loading…</p>
        ) : myClaims.length === 0 ? (
          <div className="empty-state card">
            <Truck size={40} />
            <p>You have no claims yet. Claim food from the list above.</p>
          </div>
        ) : (
          <ul className="claim-list">
            {myClaims.map((claim) => {
              const post = getPost(claim);
              const isOtpOpen = otpClaimId === claim.id;
              const isDistributeOpen = distributeClaimId === claim.id;
              return (
                <li key={claim.id} className="card claim-card">
                  <div className="claim-header">
                    <span className={`post-status status-${claim.status}`}>
                      {STATUS_LABEL[claim.status] ?? claim.status}
                    </span>
                    {post && <span className="claim-food">{post.food_type} · {post.quantity}</span>}
                  </div>
                  {post?.expiry_time && (
                    <p className="post-expiry">
                      <Clock size={14} /> Expires {new Date(post.expiry_time).toLocaleString()}
                    </p>
                  )}

                  {claim.status === 'claimed' && (
                    <div className="claim-actions">
                      {isOtpOpen ? (
                        <div className="verify-box">
                          <label>Pickup code from the donor</label>
                          <input
                            value={otpValue}
                            onChange={(e) => setOtpValue(e.target.value.replace(/\D/g, '').slice(0, 6))}
                            inputMode="numeric"
                            placeholder="6-digit code"
                            autoFocus
                          />
                          <div className="btn-row">
                            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setOtpClaimId(null)}>
                              Close
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={handleVerifyOtp}
                              disabled={otpValue.length < 6 || !!actioning}
                            >
                              {actioning === claim.id ? <Loader2 size={16} className="spin" /> : 'Confirm pickup'}
                            </button>
                          </div>
                        </div>
                      ) : (
                        <>
                          <button
                            type="button"
                            className="btn btn-accent btn-sm"
                            onClick={() => handleStartPickup(claim.id)}
                            disabled={!!actioning}
                          >
                            {actioning === claim.id ? <Loader2 size={16} className="spin" /> : 'Start pickup'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={() => handleCancel(claim.id)}
                            disabled={!!actioning}
                          >
                            <XCircle size={16} /> Cancel
                          </button>
                        </>
                      )}
                    </div>
                  )}

                  {claim.status === 'picked' && (
                    <div className="claim-actions">
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => openDistribute(claim.id)}
                        disabled={!!actioning}
                      >
                        <CheckCircle size={16} /> Mark distributed
                      </button>
                    </div>
                  )}

                  {claim.status === 'distributed' && (
                    <div className="distributed-info">
                      <CheckCircle size={16} /> Distributed · {claim.people_served} people fed
                      {claim.distribution_location && ` · ${claim.distribution_location}`}
                      {claim.impact_note && <p className="impact-note">{claim.impact_note}</p>}
                    </div>
                  )}

                  {isDistributeOpen && (
                    <div className="distribute-box">
                      <h4>Complete distribution</h4>
                      <div className="form-group">
                        <label>Distribution location *</label>
                        <input
                          value={locationText}
                          onChange={(e) => setLocationText(e.target.value)}
                          placeholder="e.g. Community centre, Shelter A"
                        />
                      </div>
                      <div className="form-group">
                        <label>Number of people fed *</label>
                        <input
                          type="number"
                          min={1}
                          value={peopleFed}
                          onChange={(e) => setPeopleFed(e.target.value)}
                          placeholder="e.g. 45"
                        />
                      </div>
                      <div className="form-group">
                        <label>Impact note (optional)</label>
                        <textarea
                          value={impactNote}
                          onChange={(e) => setImpactNote(e.target.value)}
                          rows={2}
                          maxLength={1000}
                        />
                      </div>
                      <div className="btn-row">
                        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDistributeClaimId(null)}>
                          Cancel
                        </button>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={handleDistributeSubmit}
                          disabled={!!actioning}
                        >
                          {actioning === claim.id ? <Loader2 size={16} className="spin" /> : 'Complete distribution'}
                        </button>
                      </div>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
