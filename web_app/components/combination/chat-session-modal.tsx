'use client';

import React, { useState } from 'react';
import { Modal, Form, Input, Upload, Button, Alert, Spin, Select, Tooltip, Slider, InputNumber } from 'antd';
import { UploadOutlined, InboxOutlined, MessageOutlined, CheckCircleOutlined, CloseCircleOutlined, InfoCircleOutlined } from '@ant-design/icons';
import type { UploadFile } from 'antd';
import { toast } from "sonner";
import useChatSessionManager from '../../hooks/useChatSessionManager';
import useXrayDetection from '../../hooks/useXrayDetection';
import { Type } from '@/types/folder';

const { Dragger } = Upload;

// Threshold Slider with Input Component
interface ThresholdSliderInputProps {
  value?: number;
  onChange?: (value: number | null) => void;
}

const ThresholdSliderInput: React.FC<ThresholdSliderInputProps> = ({ value = 0.5, onChange }) => {
  const handleInputChange = (val: number | null) => {
    if (val === null) {
      onChange?.(0.5);
      return;
    }
    // Validate and clamp value between 0 and 1
    const clampedValue = Math.max(0, Math.min(1, val));
    onChange?.(clampedValue);
  };

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '16px', width: '100%' }}>
      <div style={{ flex: 1, minWidth: 0 }}>
        <Slider
          min={0}
          max={1}
          step={0.0001}
          value={value}
          onChange={(val) => onChange?.(val)}
          tipFormatter={(val) => val?.toFixed(4)}
          marks={{
            0: '0',
            0.25: '0.25',
            0.5: '0.5',
            0.75: '0.75',
            1: '1'
          }}
        />
      </div>
      <div style={{ flexShrink: 0, width: '120px', display: 'flex', alignItems: 'center' }}>
        <InputNumber
          min={0}
          max={1}
          step={0.0001}
          precision={4}
          value={value}
          onChange={handleInputChange}
          style={{ width: '100%' }}
          formatter={(val) => {
            if (val === undefined || val === null) return '0.0000';
            const num = Number(val);
            if (isNaN(num)) return '0.0000';
            const clamped = Math.max(0, Math.min(1, num));
            return clamped.toFixed(4);
          }}
          parser={(val) => {
            if (!val) return 0;
            const cleaned = val.replace(/[^\d.-]/g, '');
            const parsed = parseFloat(cleaned);
            if (isNaN(parsed)) return 0;
            return Math.max(0, Math.min(1, parsed));
          }}
          controls={true}
        />
      </div>
    </div>
  );
};

interface ChatSessionModalProps {
  visible: boolean;
  onClose: () => void;
  onComplete: (data: { chatSession: { id: string; title: string }; title: string; files: File[] }) => void;
  folderData: { id: string; title: string; description?: string; type?: Type };
  patientData: { fullname: string; gender: string; id?: string } | null;
  onRefreshFolders?: () => void;
}

const ChatSessionModal: React.FC<ChatSessionModalProps> = ({ 
  visible, 
  onClose, 
  onComplete, 
  folderData, 
  patientData,
  onRefreshFolders
}) => {
  const [form] = Form.useForm();
  const [fileList, setFileList] = useState<File[]>([]);
  const [formValues, setFormValues] = useState<{ title: string; aiModel?: string }>({ title: '', aiModel: 'memory' });
  const [isValidXray, setIsValidXray] = useState<boolean>(false);
  const { createChatSession, isCreating, error, clearError } = useChatSessionManager();
  const { detectXray, isDetecting, result, error: xrayError, clearResult } = useXrayDetection();

  // AI Model options
  const aiModelOptions = [
    { label: 'Dann', value: 'dann' },
    { label: 'Vgg Cbam', value: 'vgg_cbam' },
    { label: 'Memory', value: 'memory' }, // default model
    { label: 'Ensemble', value: 'ensemble' },
  ];

  const uploadProps = {
    name: 'file',
    multiple: false,
    accept: '.png,.jpg,.jpeg,.dcm,.dicom',
    beforeUpload: async (file: File) => {
      const isValidType = ['image/png', 'image/jpeg', 'image/jpg', 'application/dicom'].includes(file.type);
      if (!isValidType) {
        toast.error('Invalid file type. Please upload PNG, JPG, JPEG, or DICOM files.');
        return false;
      }
      
      const isValidSize = file.size / 1024 / 1024 < 10; // 10MB limit
      if (!isValidSize) {
        toast.error('File size exceeds 10MB limit.');
        return false;
      }

      setFileList([file]);
      setIsValidXray(false);
      
      // Validate if the image is an X-ray (optional - allow proceeding if service unavailable)
      toast.info('Validating X-ray image...');
      const detectionResult = await detectXray(file);
      
      if (detectionResult) {
        if (detectionResult.is_xray) {
          setIsValidXray(true);
          toast.success(`Valid X-ray image detected (${(detectionResult.xray_probability * 100).toFixed(1)}% confidence)`);
        } else {
          setIsValidXray(false);
          setFileList([]); // Remove the file from the list
          clearResult();
          toast.error('This image does not appear to be an X-ray. Please upload a valid X-ray image.');
        }
      } else {
        // X-ray detection failed (service unavailable or error)
        // Allow user to proceed with a warning
        setIsValidXray(false);
        const errorMessage = xrayError || 'X-ray validation service is not available';
        toast.warning(`${errorMessage}. You can still proceed, but please ensure you upload a valid X-ray image.`);
        // Don't remove the file - allow user to proceed
      }
      
      return false; // Prevent auto upload
    },
    onRemove: () => {
      setFileList([]);
      setIsValidXray(false);
      clearResult();
    },
    showUploadList: false,
  };

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields();
      clearError(); // Clear any previous errors
      
      if (fileList.length === 0) {
        toast.error('Please select a file to upload.');
        return;
      }

      const chatSession = await createChatSession({
        title: values.title,
        xrayImage: fileList[0],
        folderId: folderData.id,
        aiModel: values.aiModel,
        threshold: values.threshold
      });

      if (chatSession) {
        onComplete({
          chatSession: chatSession,
          title: values.title,
          files: fileList
        });

        // Refresh folders to show the new chat session
        if (onRefreshFolders) {
          onRefreshFolders();
        }

        toast.success('Chat session created successfully!');
        handleClose();
      } else {
        toast.error('Failed to create chat session');
      }
    } catch (error: unknown) {
      console.error('Validation failed:', error);
      if (error) {
        toast.error('Failed to create chat session');
      }
    }
  };

  const handleClose = () => {
    form.resetFields();
    setFileList([]);
    setFormValues({ title: '', aiModel: 'memory' });
    setIsValidXray(false);
    clearResult();
    onClose();
  };

  const handleValuesChange = (_changedValues: Record<string, string>, allValues: { title: string; aiModel?: string }) => {
    setFormValues(allValues);
  };

  return (
    <Modal
      title={
        <div className="flex items-center gap-2">
          <MessageOutlined />
          <span className="text-lg font-semibold">Create New Analysis</span>
        </div>
      }
      open={visible}
      onCancel={handleClose}
      maskClosable={false}
      width={600}
      footer={[
        <Button key="cancel" onClick={handleClose} disabled={isCreating || isDetecting}>
          Cancel
        </Button>,
        <Button
          key="create"
          type="primary"
          loading={isCreating}
          onClick={handleSubmit}
          disabled={!formValues.title?.trim() || !formValues.aiModel || fileList.length === 0 || isCreating || isDetecting}
        >
          Create
        </Button>,
      ]}
    >
      <div className="mb-4 p-3 bg-gray-50 rounded-lg">
        <div className="text-sm text-gray-600 mb-1">
          <strong>Folder:</strong> {folderData.title}
        </div>
        {folderData.description && (
          <div className="text-sm text-gray-600 mb-1">
            <strong>Description:</strong> {folderData.description}
          </div>
        )}
        {patientData && (
          <div className="text-sm text-gray-600">
            <strong>Patient:</strong> {patientData.fullname} ({patientData.gender})
          </div>
        )}
      </div>

      <Form
        form={form}
        layout="vertical"
        requiredMark={false}
        onValuesChange={handleValuesChange}
      >
        {/* Title input */}
        <Form.Item
          name="title"
          label="Chat Analysis Title"
          rules={[
            { required: true, message: 'Title is required' },
            { min: 1, message: 'Title must be at least 1 characters' },
            { max: 50, message: 'Title must not exceed 50 characters' }
          ]}
        >
          <Input 
            placeholder="Enter chat session title"
            size="middle"
          />
        </Form.Item>

        {/* Select box for select type of Ai Model */}
        <Form.Item
          name="aiModel"
          label="Select AI Model"
          initialValue="memory"
          rules={[
            { required: true, message: 'AI Model is required' }
          ]}
        >
          <Select 
            placeholder="Select an AI model"
            options={aiModelOptions}
            size="middle"
          />
        </Form.Item>

        {/* Threshold input */}
        <Form.Item
          name="threshold"
          label={
            <span>
              Threshold{' '}
              <Tooltip title="Threshold is the confidence threshold for the AI model to predict the diseases. The higher the threshold, the more confident the model is in its predictions.">
                <InfoCircleOutlined style={{ cursor: 'help' }} />
              </Tooltip>
            </span>
          }
          initialValue={0.5}
          rules={[
            { required: true, message: 'Threshold is required' },
            { 
              type: 'number', 
              min: 0, 
              max: 1, 
              message: 'Threshold must be between 0 and 1',
              validator: (_, value) => {
                if (value === undefined || value === null) {
                  return Promise.reject(new Error('Threshold is required'));
                }
                const numValue = Number(value);
                if (isNaN(numValue)) {
                  return Promise.reject(new Error('Threshold must be a valid number'));
                }
                if (numValue < 0 || numValue > 1) {
                  return Promise.reject(new Error('Threshold must be between 0 and 1'));
                }
                return Promise.resolve();
              }
            }
          ]}
        >
          <ThresholdSliderInput />
        </Form.Item>

        <Form.Item
          label="Upload X-ray Image"
          help="Upload X-ray image (PNG, JPG, JPEG) - Max 10MB"
        >
          <Dragger {...uploadProps} style={{ padding: '20px' }} disabled={isDetecting}>
            <p className="ant-upload-drag-icon">
              <InboxOutlined style={{ fontSize: '48px', color: '#1890ff' }} />
            </p>
            <p className="ant-upload-text" style={{ fontSize: '16px', marginBottom: '8px' }}>
              Click or drag file to this area to upload
            </p>
            <p className="ant-upload-hint" style={{ color: '#666' }}>
              Support for PNG, JPG, JPEG files
            </p>
            <Button 
              icon={<UploadOutlined />} 
              style={{ marginTop: '16px' }}
              disabled={isDetecting}
            >
              Select Files
            </Button>
          </Dragger>
        </Form.Item>

        {/* Validation Status */}
        {isDetecting && (
          <Alert
            message="Validating X-ray Image"
            description={
              <div className="flex items-center gap-2">
                <Spin size="small" />
                <span>Please wait while we validate your image...</span>
              </div>
            }
            type="info"
            showIcon
            style={{ marginBottom: '16px' }}
          />
        )}

        {result && !isDetecting && fileList.length > 0 && result.is_xray && (
          <Alert
            message="Valid X-ray Image Detected"
            description={`Confidence: ${(result.xray_probability * 100).toFixed(1)}% • Level: ${result.confidence_level.toUpperCase()}`}
            type="success"
            showIcon
            icon={<CheckCircleOutlined />}
            style={{ marginBottom: '16px' }}
          />
        )}

        {xrayError && !isDetecting && fileList.length > 0 && (
          <Alert
            message="X-ray Validation Service Unavailable"
            description={xrayError + '. You can still proceed, but please ensure you upload a valid X-ray image.'}
            type="warning"
            showIcon
            style={{ marginBottom: '16px' }}
          />
        )}

        {fileList.length > 0 && (
          <div style={{ marginTop: '16px' }}>
            <h4 style={{ marginBottom: '8px', color: '#333' }}>
              Selected File
            </h4>
            <div style={{ maxHeight: '120px', overflowY: 'auto' }}>
              {fileList.map((file, index) => (
                <div 
                  key={index}
                  style={{ 
                    padding: '8px 12px', 
                    background: '#f5f5f5', 
                    borderRadius: '4px',
                    marginBottom: '4px',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center'
                  }}
                >
                  <span style={{ fontSize: '14px' }}>{file.name}</span>
                  <span style={{ fontSize: '12px', color: '#666' }}>
                    {(file.size / 1024 / 1024).toFixed(2)} MB
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </Form>
    </Modal>
  );
};

export default ChatSessionModal;
