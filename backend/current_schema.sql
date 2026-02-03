--
-- PostgreSQL database dump
--

\restrict 3ltzzeHqYtISHHYI47eUb4SDepjisbC8EkcnkE4SFLTf2eLgQMVNUMqqfx5O4BO

-- Dumped from database version 16.10
-- Dumped by pg_dump version 17.6

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: update_last_updated_column(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.update_last_updated_column() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.last_updated = NOW();
    RETURN NEW;
END;
$$;


ALTER FUNCTION public.update_last_updated_column() OWNER TO postgres;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: admin_accounts; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.admin_accounts (
    admin_id integer NOT NULL,
    full_name character varying(100) NOT NULL,
    email character varying(100) NOT NULL,
    password_hash text NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.admin_accounts OWNER TO postgres;

--
-- Name: admin_accounts_admin_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.admin_accounts_admin_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.admin_accounts_admin_id_seq OWNER TO postgres;

--
-- Name: admin_accounts_admin_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.admin_accounts_admin_id_seq OWNED BY public.admin_accounts.admin_id;


--
-- Name: detection_log; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.detection_log (
    log_id integer NOT NULL,
    belongs_to integer,
    "timestamp" timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    device_name character varying(100) NOT NULL,
    source_hash_id character(64),
    source_keyword_id integer,
    trigger_type character varying(25) NOT NULL,
    confidence_score double precision NOT NULL,
    severity character varying(10) NOT NULL,
    detection_source character varying(20) DEFAULT 'system'::character varying,
    review_status character varying(20) DEFAULT 'New'::character varying,
    review_origin character varying(20) DEFAULT 'Admin'::character varying,
    review_notes text,
    asset_name character varying(255),
    webcam_url text NOT NULL,
    screen_url text NOT NULL,
    CONSTRAINT detection_log_detection_source_check CHECK (((detection_source)::text = ANY ((ARRAY['system'::character varying, 'user'::character varying])::text[]))),
    CONSTRAINT detection_log_review_origin_check CHECK (((review_origin)::text = ANY ((ARRAY['Admin'::character varying, 'User'::character varying])::text[]))),
    CONSTRAINT detection_log_review_status_check CHECK (((review_status)::text = ANY ((ARRAY['New'::character varying, 'True Positive'::character varying, 'False Positive'::character varying])::text[]))),
    CONSTRAINT detection_log_severity_check CHECK (((severity)::text = ANY ((ARRAY['Low'::character varying, 'High'::character varying])::text[])))
);


ALTER TABLE public.detection_log OWNER TO postgres;

--
-- Name: detection_log_log_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.detection_log_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.detection_log_log_id_seq OWNER TO postgres;

--
-- Name: detection_log_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.detection_log_log_id_seq OWNED BY public.detection_log.log_id;


--
-- Name: device_inventory; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.device_inventory (
    device_id text NOT NULL,
    hostname text NOT NULL,
    os_version text,
    app_version text,
    ip_address text,
    last_seen timestamp without time zone DEFAULT now(),
    status text DEFAULT 'offline'::text,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    CONSTRAINT device_inventory_status_check CHECK ((status = ANY (ARRAY['online'::text, 'offline'::text])))
);


ALTER TABLE public.device_inventory OWNER TO postgres;

--
-- Name: TABLE device_inventory; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON TABLE public.device_inventory IS 'Tracks DLP endpoint devices with heartbeat monitoring';


--
-- Name: excluded_asset; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.excluded_asset (
    hash_id character(64) NOT NULL,
    asset_name character varying(255) NOT NULL,
    file_path character varying(512) NOT NULL,
    is_application boolean NOT NULL,
    created_by integer NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE public.excluded_asset OWNER TO postgres;

--
-- Name: false_positive_detection; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.false_positive_detection (
    fp_id integer NOT NULL,
    original_log_id integer,
    invalidation_reason text,
    reviewer_admin_id integer,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE public.false_positive_detection OWNER TO postgres;

--
-- Name: false_positive_detection_fp_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.false_positive_detection_fp_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.false_positive_detection_fp_id_seq OWNER TO postgres;

--
-- Name: false_positive_detection_fp_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.false_positive_detection_fp_id_seq OWNED BY public.false_positive_detection.fp_id;


--
-- Name: false_positive_keywords; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.false_positive_keywords (
    fp_id integer NOT NULL,
    keyword_id integer NOT NULL,
    submitted_by_user_id integer,
    hash_id character(64),
    asset_name character varying(255) NOT NULL,
    asset_type character varying(20) NOT NULL,
    source character varying(25) NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    review_status character varying(15) DEFAULT 'new'::character varying,
    CONSTRAINT false_positive_keywords_asset_type_check CHECK (((asset_type)::text = ANY (ARRAY[('doc'::character varying)::text, ('app'::character varying)::text]))),
    CONSTRAINT false_positive_keywords_source_check CHECK (((source)::text = ANY ((ARRAY['inline_confirmation'::character varying, 'ticket'::character varying])::text[])))
);


ALTER TABLE public.false_positive_keywords OWNER TO postgres;

--
-- Name: false_positive_keywords_fp_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.false_positive_keywords_fp_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.false_positive_keywords_fp_id_seq OWNER TO postgres;

--
-- Name: false_positive_keywords_fp_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.false_positive_keywords_fp_id_seq OWNED BY public.false_positive_keywords.fp_id;


--
-- Name: last_seen; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.last_seen (
    last_seen_id integer NOT NULL,
    profile_id integer,
    hash_id character(64) NOT NULL,
    last_heartbeat_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE public.last_seen OWNER TO postgres;

--
-- Name: last_seen_last_seen_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.last_seen ALTER COLUMN last_seen_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.last_seen_last_seen_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: monitored_asset; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.monitored_asset (
    hash_id character(64) NOT NULL,
    asset_name character varying(255) NOT NULL,
    file_path character varying(512) NOT NULL,
    is_application boolean NOT NULL,
    category character varying(50) NOT NULL,
    screen_blurring_status boolean NOT NULL,
    created_by integer NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_by integer NOT NULL,
    last_updated timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


ALTER TABLE public.monitored_asset OWNER TO postgres;

--
-- Name: ocr_keywords; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.ocr_keywords (
    keyword_id integer NOT NULL,
    keyword_value character varying(255) NOT NULL,
    keyword_type character varying(50) NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    created_by integer NOT NULL,
    is_active boolean DEFAULT true
);


ALTER TABLE public.ocr_keywords OWNER TO postgres;

--
-- Name: ocr_keywords_keyword_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.ocr_keywords_keyword_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.ocr_keywords_keyword_id_seq OWNER TO postgres;

--
-- Name: ocr_keywords_keyword_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.ocr_keywords_keyword_id_seq OWNED BY public.ocr_keywords.keyword_id;


--
-- Name: system_audit_log; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.system_audit_log (
    log_id integer NOT NULL,
    action_time timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    action_type character varying(50) NOT NULL,
    table_name character varying(50) NOT NULL,
    record_id_affected character varying(255) NOT NULL,
    admin_user_id integer
);


ALTER TABLE public.system_audit_log OWNER TO postgres;

--
-- Name: system_audit_log_log_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.system_audit_log_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.system_audit_log_log_id_seq OWNER TO postgres;

--
-- Name: system_audit_log_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.system_audit_log_log_id_seq OWNED BY public.system_audit_log.log_id;


--
-- Name: system_config; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.system_config (
    config_key character varying(100) NOT NULL,
    config_value text NOT NULL,
    value_type character varying(50) NOT NULL,
    description text
);


ALTER TABLE public.system_config OWNER TO postgres;

--
-- Name: system_settings; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.system_settings (
    config_id integer DEFAULT 1 NOT NULL,
    last_updated_ts timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    yolo_sensitivity double precision NOT NULL,
    ocr_sensitivity double precision NOT NULL,
    yolo_scan_interval_s double precision NOT NULL,
    ocr_scan_interval_s double precision NOT NULL,
    data_retention_days integer NOT NULL,
    high_risk_threshold integer NOT NULL,
    CONSTRAINT system_settings_config_id_check CHECK ((config_id = 1))
);


ALTER TABLE public.system_settings OWNER TO postgres;

--
-- Name: ticket_conversation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.ticket_conversation (
    message_id integer NOT NULL,
    ticket_id integer,
    "timestamp" timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    sender_id integer,
    sender_admin_id integer,
    message text
);


ALTER TABLE public.ticket_conversation OWNER TO postgres;

--
-- Name: ticket_conversation_message_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.ticket_conversation_message_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.ticket_conversation_message_id_seq OWNER TO postgres;

--
-- Name: ticket_conversation_message_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.ticket_conversation_message_id_seq OWNED BY public.ticket_conversation.message_id;


--
-- Name: ticket_management; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.ticket_management (
    ticket_id integer NOT NULL,
    submitted_by_user_id integer,
    ticket_category character varying(25) NOT NULL,
    status character varying(50) DEFAULT 'OPEN'::character varying NOT NULL,
    log_id integer,
    description text,
    timestamp_open timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    timestamp_closed timestamp with time zone,
    closed_by_admin_id integer,
    resolution_detail character varying(50)
);


ALTER TABLE public.ticket_management OWNER TO postgres;

--
-- Name: ticket_management_ticket_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.ticket_management_ticket_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.ticket_management_ticket_id_seq OWNER TO postgres;

--
-- Name: ticket_management_ticket_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.ticket_management_ticket_id_seq OWNED BY public.ticket_management.ticket_id;


--
-- Name: user_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.user_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.user_id_seq OWNER TO postgres;

--
-- Name: user_profile; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.user_profile (
    profile_id integer NOT NULL,
    user_id character varying(50) NOT NULL,
    full_name character varying(100) NOT NULL,
    email character varying(100),
    phone_number character varying(20),
    department character varying(100),
    job_position character varying(100),
    device_name character varying(100),
    account_status character varying(20) DEFAULT 'Active'::character varying NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    monitoring_status character varying(20) DEFAULT 'Inactive'::character varying,
    password_hash text,
    requires_password_change boolean DEFAULT true,
    login_enabled boolean DEFAULT true
);


ALTER TABLE public.user_profile OWNER TO postgres;

--
-- Name: user_profile_profile_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.user_profile ALTER COLUMN profile_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.user_profile_profile_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: admin_accounts admin_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.admin_accounts ALTER COLUMN admin_id SET DEFAULT nextval('public.admin_accounts_admin_id_seq'::regclass);


--
-- Name: detection_log log_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detection_log ALTER COLUMN log_id SET DEFAULT nextval('public.detection_log_log_id_seq'::regclass);


--
-- Name: false_positive_detection fp_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_detection ALTER COLUMN fp_id SET DEFAULT nextval('public.false_positive_detection_fp_id_seq'::regclass);


--
-- Name: false_positive_keywords fp_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_keywords ALTER COLUMN fp_id SET DEFAULT nextval('public.false_positive_keywords_fp_id_seq'::regclass);


--
-- Name: ocr_keywords keyword_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ocr_keywords ALTER COLUMN keyword_id SET DEFAULT nextval('public.ocr_keywords_keyword_id_seq'::regclass);


--
-- Name: system_audit_log log_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.system_audit_log ALTER COLUMN log_id SET DEFAULT nextval('public.system_audit_log_log_id_seq'::regclass);


--
-- Name: ticket_conversation message_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_conversation ALTER COLUMN message_id SET DEFAULT nextval('public.ticket_conversation_message_id_seq'::regclass);


--
-- Name: ticket_management ticket_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_management ALTER COLUMN ticket_id SET DEFAULT nextval('public.ticket_management_ticket_id_seq'::regclass);


--
-- Name: admin_accounts admin_accounts_email_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.admin_accounts
    ADD CONSTRAINT admin_accounts_email_key UNIQUE (email);


--
-- Name: admin_accounts admin_accounts_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.admin_accounts
    ADD CONSTRAINT admin_accounts_pkey PRIMARY KEY (admin_id);


--
-- Name: detection_log detection_log_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detection_log
    ADD CONSTRAINT detection_log_pkey PRIMARY KEY (log_id);


--
-- Name: device_inventory device_inventory_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.device_inventory
    ADD CONSTRAINT device_inventory_pkey PRIMARY KEY (device_id);


--
-- Name: excluded_asset excluded_asset_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.excluded_asset
    ADD CONSTRAINT excluded_asset_pkey PRIMARY KEY (hash_id);


--
-- Name: false_positive_detection false_positive_detection_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_detection
    ADD CONSTRAINT false_positive_detection_pkey PRIMARY KEY (fp_id);


--
-- Name: false_positive_keywords false_positive_keywords_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_keywords
    ADD CONSTRAINT false_positive_keywords_pkey PRIMARY KEY (fp_id);


--
-- Name: last_seen last_seen_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.last_seen
    ADD CONSTRAINT last_seen_pkey PRIMARY KEY (last_seen_id);


--
-- Name: last_seen last_seen_profile_id_hash_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.last_seen
    ADD CONSTRAINT last_seen_profile_id_hash_id_key UNIQUE (profile_id, hash_id);


--
-- Name: monitored_asset monitored_asset_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.monitored_asset
    ADD CONSTRAINT monitored_asset_pkey PRIMARY KEY (hash_id);


--
-- Name: ocr_keywords ocr_keywords_keyword_value_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ocr_keywords
    ADD CONSTRAINT ocr_keywords_keyword_value_key UNIQUE (keyword_value);


--
-- Name: ocr_keywords ocr_keywords_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ocr_keywords
    ADD CONSTRAINT ocr_keywords_pkey PRIMARY KEY (keyword_id);


--
-- Name: system_audit_log system_audit_log_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.system_audit_log
    ADD CONSTRAINT system_audit_log_pkey PRIMARY KEY (log_id);


--
-- Name: system_config system_config_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.system_config
    ADD CONSTRAINT system_config_pkey PRIMARY KEY (config_key);


--
-- Name: system_settings system_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.system_settings
    ADD CONSTRAINT system_settings_pkey PRIMARY KEY (config_id);


--
-- Name: ticket_conversation ticket_conversation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_conversation
    ADD CONSTRAINT ticket_conversation_pkey PRIMARY KEY (message_id);


--
-- Name: ticket_management ticket_management_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_management
    ADD CONSTRAINT ticket_management_pkey PRIMARY KEY (ticket_id);


--
-- Name: user_profile user_profile_email_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_profile
    ADD CONSTRAINT user_profile_email_key UNIQUE (email);


--
-- Name: user_profile user_profile_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_profile
    ADD CONSTRAINT user_profile_pkey PRIMARY KEY (profile_id);


--
-- Name: user_profile user_profile_user_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.user_profile
    ADD CONSTRAINT user_profile_user_id_key UNIQUE (user_id);


--
-- Name: idx_device_last_seen; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_device_last_seen ON public.device_inventory USING btree (last_seen);


--
-- Name: idx_device_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_device_status ON public.device_inventory USING btree (status);


--
-- Name: idx_fpk_hash_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_fpk_hash_id ON public.false_positive_keywords USING btree (hash_id);


--
-- Name: idx_fpk_keyword_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_fpk_keyword_id ON public.false_positive_keywords USING btree (keyword_id);


--
-- Name: idx_last_seen_hash; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_last_seen_hash ON public.last_seen USING btree (hash_id);


--
-- Name: idx_user_email; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_user_email ON public.user_profile USING btree (email);


--
-- Name: monitored_asset update_monitored_asset_last_updated; Type: TRIGGER; Schema: public; Owner: postgres
--

CREATE TRIGGER update_monitored_asset_last_updated BEFORE UPDATE ON public.monitored_asset FOR EACH ROW EXECUTE FUNCTION public.update_last_updated_column();


--
-- Name: detection_log detection_log_belongs_to_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detection_log
    ADD CONSTRAINT detection_log_belongs_to_fkey FOREIGN KEY (belongs_to) REFERENCES public.user_profile(profile_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: detection_log detection_log_source_hash_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detection_log
    ADD CONSTRAINT detection_log_source_hash_id_fkey FOREIGN KEY (source_hash_id) REFERENCES public.monitored_asset(hash_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: detection_log detection_log_source_keyword_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detection_log
    ADD CONSTRAINT detection_log_source_keyword_id_fkey FOREIGN KEY (source_keyword_id) REFERENCES public.ocr_keywords(keyword_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- Name: excluded_asset excluded_asset_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.excluded_asset
    ADD CONSTRAINT excluded_asset_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.admin_accounts(admin_id);


--
-- Name: false_positive_detection false_positive_detection_original_log_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_detection
    ADD CONSTRAINT false_positive_detection_original_log_id_fkey FOREIGN KEY (original_log_id) REFERENCES public.detection_log(log_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: false_positive_detection false_positive_detection_reviewer_admin_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_detection
    ADD CONSTRAINT false_positive_detection_reviewer_admin_id_fkey FOREIGN KEY (reviewer_admin_id) REFERENCES public.admin_accounts(admin_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- Name: false_positive_keywords false_positive_keywords_hash_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_keywords
    ADD CONSTRAINT false_positive_keywords_hash_id_fkey FOREIGN KEY (hash_id) REFERENCES public.monitored_asset(hash_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: false_positive_keywords false_positive_keywords_keyword_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_keywords
    ADD CONSTRAINT false_positive_keywords_keyword_id_fkey FOREIGN KEY (keyword_id) REFERENCES public.ocr_keywords(keyword_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: false_positive_keywords false_positive_keywords_submitted_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.false_positive_keywords
    ADD CONSTRAINT false_positive_keywords_submitted_by_user_id_fkey FOREIGN KEY (submitted_by_user_id) REFERENCES public.user_profile(profile_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: last_seen last_seen_hash_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.last_seen
    ADD CONSTRAINT last_seen_hash_id_fkey FOREIGN KEY (hash_id) REFERENCES public.monitored_asset(hash_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: last_seen last_seen_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.last_seen
    ADD CONSTRAINT last_seen_profile_id_fkey FOREIGN KEY (profile_id) REFERENCES public.user_profile(profile_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: monitored_asset monitored_asset_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.monitored_asset
    ADD CONSTRAINT monitored_asset_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.admin_accounts(admin_id);


--
-- Name: monitored_asset monitored_asset_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.monitored_asset
    ADD CONSTRAINT monitored_asset_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.admin_accounts(admin_id);


--
-- Name: ocr_keywords ocr_keywords_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ocr_keywords
    ADD CONSTRAINT ocr_keywords_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.admin_accounts(admin_id);


--
-- Name: system_audit_log system_audit_log_admin_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.system_audit_log
    ADD CONSTRAINT system_audit_log_admin_user_id_fkey FOREIGN KEY (admin_user_id) REFERENCES public.admin_accounts(admin_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- Name: ticket_conversation ticket_conversation_sender_admin_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_conversation
    ADD CONSTRAINT ticket_conversation_sender_admin_id_fkey FOREIGN KEY (sender_admin_id) REFERENCES public.admin_accounts(admin_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- Name: ticket_conversation ticket_conversation_sender_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_conversation
    ADD CONSTRAINT ticket_conversation_sender_id_fkey FOREIGN KEY (sender_id) REFERENCES public.user_profile(profile_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- Name: ticket_conversation ticket_conversation_ticket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_conversation
    ADD CONSTRAINT ticket_conversation_ticket_id_fkey FOREIGN KEY (ticket_id) REFERENCES public.ticket_management(ticket_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- Name: ticket_management ticket_management_closed_by_admin_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_management
    ADD CONSTRAINT ticket_management_closed_by_admin_id_fkey FOREIGN KEY (closed_by_admin_id) REFERENCES public.admin_accounts(admin_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- Name: ticket_management ticket_management_log_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_management
    ADD CONSTRAINT ticket_management_log_id_fkey FOREIGN KEY (log_id) REFERENCES public.detection_log(log_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- Name: ticket_management ticket_management_submitted_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ticket_management
    ADD CONSTRAINT ticket_management_submitted_by_user_id_fkey FOREIGN KEY (submitted_by_user_id) REFERENCES public.user_profile(profile_id) ON UPDATE CASCADE ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict 3ltzzeHqYtISHHYI47eUb4SDepjisbC8EkcnkE4SFLTf2eLgQMVNUMqqfx5O4BO

